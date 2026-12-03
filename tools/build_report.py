"""Tạo báo cáo Word từ log QDC đã hoàn thành, giữ số liệu có thể đối chiếu."""

import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import median

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Inches, Pt, RGBColor
from docx.enum.style import WD_STYLE_TYPE
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.opc.packuri import PackURI
from docx.opc.part import XmlPart
from PIL import Image


ROOT = Path(__file__).resolve().parents[1]
MODE_NAMES = {'every': 'Mọi frame', 'periodic': 'Mỗi 3 frame', 'adaptive': 'Thích nghi'}


def read_runs(folder):
    runs = [json.loads(path.read_text(encoding='utf-8')) for path in sorted(folder.glob('*/summary.json'))]
    runs = [run for run in runs if run.get('status') == 'complete' and run.get('app_version') == '0.3.0']
    if set(run['mode'] for run in runs) != set(MODE_NAMES):
        raise ValueError('Need completed QDC runs for all three modes.')
    keys = ('model_sha256','input_sha256','input_shape','confidence_threshold','nms_iou_threshold',
            'line_axis','line_position','classes','replay_fps','soc','android','runtime')
    for key in keys:
        if len({str(run[key]) for run in runs}) != 1:
            raise ValueError(f'Inconsistent benchmark configuration: {key}')
    return runs


def number(value, digits=1):
    return f'{value:.{digits}f}'.replace('.', ',')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--runs', type=Path, required=True)
    parser.add_argument('--output', type=Path, default=ROOT/'docs'/'report'/'BaoCao_MotoEdgeRT.docx')
    parser.add_argument('--figure-dir', type=Path, default=ROOT/'.tools'/'report-work')
    parser.add_argument('--screenshot',type=Path)
    args = parser.parse_args()
    runs = read_runs(args.runs)
    groups = {mode:[run for run in runs if run['mode']==mode] for mode in MODE_NAMES}
    first = runs[0]
    doc = Document()
    section = doc.sections[0]
    section.page_width, section.page_height = Inches(8.5), Inches(11)
    section.top_margin = section.bottom_margin = section.left_margin = section.right_margin = Inches(1)
    for name in ('Normal','Title','Subtitle','Heading 1','Heading 2','Caption'):
        style = doc.styles[name]
        style.font.name = 'Times New Roman'
        style.font.color.rgb = RGBColor(0,0,0)
        style.font.size = Pt(12)
        style.paragraph_format.space_after = Pt(6)
        style.paragraph_format.line_spacing = 1.1
        style.element.get_or_add_rPr().rFonts.set(qn('w:eastAsia'),'Times New Roman')
        font_attributes = style.element.get_or_add_rPr().rFonts
        for attribute in list(font_attributes.attrib):
            if attribute.lower().endswith('theme'):
                del font_attributes.attrib[attribute]
        font_attributes.set(qn('w:cs'),'Times New Roman')
    doc.styles['Title'].font.size = Pt(18)
    doc.styles['Heading 1'].font.size = Pt(15)
    doc.styles['Heading 2'].font.size = Pt(13)
    doc.styles['Caption'].font.size = Pt(10.5)
    for name in ('Heading 1','Heading 2'):
        doc.styles[name].paragraph_format.keep_with_next = True
        doc.styles[name].paragraph_format.space_before = Pt(10)
    for border in doc.styles['Title'].element.xpath('./w:pPr/w:pBdr/w:bottom'):
        border.set(qn('w:val'),'nil')
    note_style = doc.styles.add_style('Footnote Text',WD_STYLE_TYPE.PARAGRAPH)
    note_style.base_style = doc.styles['Normal']
    note_style.font.name = 'Times New Roman'
    note_style.font.size = Pt(10)
    note_style.paragraph_format.space_after = Pt(3)
    notes_root = OxmlElement('w:footnotes')
    for note_id,note_type,tag in ((-1,'separator','separator'),(0,'continuationSeparator','continuationSeparator')):
        note = OxmlElement('w:footnote')
        note.set(qn('w:id'),str(note_id))
        note.set(qn('w:type'),note_type)
        p = OxmlElement('w:p')
        r = OxmlElement('w:r')
        r.append(OxmlElement('w:'+tag))
        p.append(r)
        note.append(p)
        notes_root.append(note)
    notes_part = XmlPart(PackURI('/word/footnotes.xml'),
        'application/vnd.openxmlformats-officedocument.wordprocessingml.footnotes+xml',notes_root,doc.part.package)
    doc.part.relate_to(notes_part,RT.FOOTNOTES)
    notes = {
        '[[FN_TASK]]': ('Bài tập về nhà Computer Vision on Edge AI, BT6-CVApp.docx, mục 3 và 5.',None,None),
        '[[FN_ONNX]]': ('Ultralytics, mục Output Format, truy cập ngày 03/12/2026. ',
            'ONNX Export for YOLO26 Models','https://docs.ultralytics.com/integrations/onnx#output-format'),
        '[[FN_QDC]]': ('Qualcomm, hướng dẫn kết nối thiết bị, truy cập ngày 03/12/2026. ',
            'Mobile Session','https://qdc.qualcomm.com/support/user-guide/interactive-sessions/interact-with-devices/mobile-session'),
        '[[FN_VIDEO]]': ('Nick Nguyen, video gốc theo CC BY-SA 2.0. Bản dùng trong dự án lấy 20 giây đầu, 15 FPS. ',
            'Hanoi traffic','https://commons.wikimedia.org/wiki/File:Hanoi_traffic.ogv'),
        '[[FN_CODE]]': ('Nguyễn Huy Đức, MotoEdge RT, phiên bản 0.3.0, mã nguồn và dữ liệu thử nghiệm. ',
            'Kho mã nguồn GitHub','https://github.com/huyducnguyen0/motoedge-rt-buoi6'),
    }

    def add_note(paragraph, marker):
        note_id = len(notes_root)-1
        reference_run = paragraph.add_run()
        reference_run.font.superscript = True
        reference = OxmlElement('w:footnoteReference')
        reference.set(qn('w:id'),str(note_id))
        reference_run._r.append(reference)
        note = OxmlElement('w:footnote')
        note.set(qn('w:id'),str(note_id))
        p = OxmlElement('w:p')
        ppr = OxmlElement('w:pPr')
        style = OxmlElement('w:pStyle')
        style.set(qn('w:val'),note_style.style_id)
        ppr.append(style)
        p.append(ppr)
        r = OxmlElement('w:r')
        rpr = OxmlElement('w:rPr')
        align = OxmlElement('w:vertAlign')
        align.set(qn('w:val'),'superscript')
        rpr.append(align)
        r.append(rpr)
        r.append(OxmlElement('w:footnoteRef'))
        p.append(r)
        text,label,url = notes[marker]
        r = OxmlElement('w:r')
        value = OxmlElement('w:t')
        value.set(qn('xml:space'),'preserve')
        value.text = ' '+text
        r.append(value)
        p.append(r)
        if url:
            hyperlink = OxmlElement('w:hyperlink')
            hyperlink.set(qn('r:id'),notes_part.relate_to(url,RT.HYPERLINK,is_external=True))
            r = OxmlElement('w:r')
            value = OxmlElement('w:t')
            value.text = label
            r.append(value)
            hyperlink.append(r)
            p.append(hyperlink)
        note.append(p)
        notes_root.append(note)
    footer = section.footer.paragraphs[0]
    footer.add_run('MotoEdge RT, phiên bản 0.3.0')
    tab = OxmlElement('w:ptab')
    for key,value in (('alignment','right'),('relativeTo','margin'),('leader','none')):
        tab.set(qn('w:'+key),value)
    footer.add_run()._r.append(tab)
    field = OxmlElement('w:fldSimple')
    field.set(qn('w:instr'),'PAGE')
    footer._p.append(field)
    for run in footer.runs:
        run.font.name = 'Times New Roman'
        run.font.size = Pt(10)

    def paragraph(text, note=None):
        p = doc.add_paragraph(text)
        if note:
            add_note(p,note)
        return p

    def table(headers, rows, widths):
        result = doc.add_table(rows=1, cols=len(headers))
        result.alignment = WD_TABLE_ALIGNMENT.CENTER
        result.autofit = False
        for column,width in zip(result.columns,widths):
            column.width = Inches(width)
        repeat = OxmlElement('w:tblHeader')
        result.rows[0]._tr.get_or_add_trPr().append(repeat)
        for cell,text in zip(result.rows[0].cells,headers):
            cell.text = str(text)
            shade = OxmlElement('w:shd')
            shade.set(qn('w:fill'),'E8EDF2')
            cell._tc.get_or_add_tcPr().append(shade)
        for row in rows:
            for cell,text in zip(result.add_row().cells,row):
                cell.text = str(text)
        for row in result.rows:
            for cell,width in zip(row.cells,widths):
                cell.width = Inches(width)
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.TOP
                for p in cell.paragraphs:
                    p.paragraph_format.space_after = Pt(4)
                    for run in p.runs:
                        run.font.name = 'Times New Roman'
                        run.font.size = Pt(10.5)
            no_split = OxmlElement('w:cantSplit')
            row._tr.get_or_add_trPr().append(no_split)
        for cell in result.rows[0].cells:
            for p in cell.paragraphs:
                for run in p.runs:
                    run.bold = True
        return result

    doc.add_paragraph('MotoEdge RT', 'Title')
    paragraph('Báo cáo bài tập buổi 6, Computer Vision on Edge AI')
    paragraph('Hoàn thiện ngày 03/12/2026, phiên bản 0.3.0')
    doc.add_heading('Bài toán và mục tiêu',level=1)
    paragraph('MotoEdge RT đếm lượt xe máy qua một vạch trong video giao thông camera cố định. '
              'Người dùng chọn video, vị trí và hướng vạch. Ứng dụng phát hiện xe, giữ ID qua các khung hình, '
              'ghi nhận chiều qua vạch và hiển thị kết quả trên Android. Với QDC, đề bài cho phép dùng ảnh hoặc video có sẵn làm đầu vào.', '[[FN_TASK]]')
    paragraph('Mục tiêu triển khai là chạy toàn bộ suy luận và logic trên thiết bị Edge. '
              'Mục tiêu thử nghiệm là replay 15 FPS với ngân sách khoảng 66,67 ms mỗi slot, '
              'đồng thời quan sát ảnh hưởng của tần suất detector đến chi phí xử lý và số đếm.')
    doc.add_heading('Kiến trúc xử lý',level=1)
    table(['Giai đoạn','Cách triển khai'],[
        ('Thu nhận','Giải mã clip lưu trên Android bằng MediaMetadataRetriever'),
        ('Tiền xử lý','Resize giữ tỉ lệ, đệm xám, RGB, chia 255, tensor NCHW'),
        ('Suy luận','File yolo26n.onnx, ONNX Runtime CPU, 4 intra-op threads'),
        ('Hậu xử lý','Lọc confidence, NMS cùng lớp, đổi tọa độ về ảnh'),
        ('Logic ứng dụng','Tracker, dự đoán vị trí và đếm lượt qua vạch'),
        ('Đầu ra','Khung xe, ID, bộ đếm, thời gian và log CSV/JSON'),
    ],[1.35,5.15])
    paragraph('File model nhận float32 [1,3,640,640] và trả [1,84,8400]. '
              'Cách giải mã dùng 4 giá trị vị trí và 80 điểm lớp COCO, sau đó lọc confidence 0,25 và NMS IoU 0,50. '
              'SHA-256 của model và clip được lưu trong từng summary.json.', '[[FN_ONNX]]')

    doc.add_page_break()
    doc.add_heading('Tracking và đếm qua vạch',level=1)
    paragraph('Tracker baseline tự cài ghép các khung cùng lớp theo độ chồng lấn và khoảng cách, '
              'sau đó cập nhật vận tốc để dự đoán giữa các lượt detector. Track được giữ tối đa 0,8 giây '
              'từ lần quan sát cuối để có cơ hội nối lại khi bị che ngắn.')
    paragraph('Bộ đếm dùng điểm giữa cạnh dưới khung xe. Khi điểm neo đổi hẳn phía qua vùng đệm 1% kích thước ảnh '
              'quanh vạch và track đã có ít nhất hai quan sát, hệ thống ghi nhận lượt qua. '
              'Mỗi ID được tính tối đa một lượt theo mỗi hướng. Với vạch dọc, chiều dương là trái sang phải. '
              'Với vạch ngang, chiều dương là trên xuống dưới.')
    paragraph('Khi chủ động bỏ lượt dò, tracker dự đoán vị trí và vẽ khung vàng. Khi detector đã chạy nhưng không có kết quả, '
              'track chưa khớp được giữ trong bộ nhớ nhưng ẩn ở frame đó. Bộ đếm xác nhận lượt qua bằng detection thật. '
              'Cách tách hai trạng thái này tránh việc xem một lượt bỏ detector như một lần quan sát không thấy xe.')
    doc.add_heading('Các chính sách gọi detector',level=1)
    table(['Chế độ','Quy tắc'],[
        ('Mọi frame','Dò ở mỗi slot còn điều kiện xử lý'),
        ('Mỗi 3 frame','Giữ khoảng cách ít nhất 3 slot giữa hai lượt dò'),
        ('Thích nghi','Dò khi chưa có track, cảnh thay đổi mạnh, track gần vạch hoặc đã bỏ 6 lượt dò'),
    ],[1.35,5.15])
    paragraph('Bản này thử luật chọn thời điểm chạy model 640. Số lần gọi detector và tổng thời gian inference '
              'được ghi để đối chiếu ngân sách thực dùng. Đánh giá chính sách tại ngân sách tương đương '
              'là bước tiếp theo trước khi kết luận về lợi ích chất lượng.')
    doc.add_heading('Giao diện và kiểm tra',level=1)
    paragraph('App tích hợp clip mẫu, chọn video qua bộ chọn file Android, chọn nhóm xe, hướng/vị trí vạch và chế độ dò. '
              'Các nút thiết lập bị khóa trong lúc chạy để giữ cấu hình nhất quán. Sau khi hoàn thành, người dùng xuất log ZIP. '
              'Các ca hồi quy Python và Java kiểm tra ID qua lượt bỏ dò, mất detection ngắn, hết hạn track, rung quanh vạch '
              'và giới hạn đếm lặp. Lõi Java được kiểm tra với raw output ONNX dùng trong bài ảnh.')

    doc.add_page_break()
    doc.add_heading('Thiết lập đánh giá trên QDC',level=1)
    paragraph(f'Thiết bị báo {first["device"]}, SoC {first["soc"]}, Android {first["android"]}. '
              'APK dùng ONNX Runtime 1.32.0 CPU với bốn intra-op threads. '
              'QDC cung cấp kết nối ADB qua SSH để cài và chạy app trên thiết bị.', '[[FN_QDC]]')
    paragraph('Clip mẫu Hanoi traffic của Nick Nguyen được lấy 20 giây đầu và lấy mẫu 15 FPS, gồm 300 frame, '
              'kích thước nguồn 400×300. Android giải mã ra Bitmap 640×480. '
              'Cả ba chế độ dùng lớp xe máy, vạch dọc ở 50%, cùng model và cùng ngưỡng. '
              'Mỗi lượt warm-up ba lần trước phép đo.', '[[FN_VIDEO]]')
    paragraph(f'Bộ số liệu gồm {len(runs)} lượt hoàn thành. Script xoay vòng thứ tự ba chế độ theo lần lặp. '
              'Các lượt benchmark được thu riêng với các lượt quay màn hình trong video demo.')
    result_rows = []
    count_rows = []
    for mode,group in groups.items():
        metric = lambda key: median(run[key] for run in group)
        result_rows.append([MODE_NAMES[mode], str(len(group)), number(metric('mean_inference_ms')),
            number(metric('delivered_fps_wall'),2), number(metric('p95_release_to_draw_ms')),
            number(metric('deadline_miss_fraction')*100), number(metric('frames_dropped'),0)])
        positives = [run['positive_count'] for run in group]
        count_rows.append([MODE_NAMES[mode],f'{min(positives)}–{max(positives)}',
            f'{min(run["detector_calls"] for run in group)}–{max(run["detector_calls"] for run in group)}'])
    doc.add_heading('Kết quả đo',level=1)
    table(['Chế độ','n','Infer.\nms','FPS\nđầu ra','p95\nms','Trễ\n%','Bỏ\nframe'],result_rows,
          [1.28,.3,.95,.95,.95,1.02,1.05])
    paragraph('Giá trị là trung vị của từng chỉ số giữa các lần chạy trong cùng chế độ. '
              'n là số lượt hoàn thành. p95 tính trên đầu ra đã được vẽ. Tỷ lệ trễ tính cả slot xử lý xong muộn '
              'và slot bị bỏ, chia toàn bộ slot đã nhận.')
    table(['Chế độ','Lượt đếm chiều +, min–max','Số lượt detector, min–max'],count_rows,[1.45,2.5,2.55])
    paragraph('Số đếm là dự đoán của hệ thống. Clip chưa có nhãn độc lập, nên bảng này phản ánh độ nhạy của pipeline '
              'với lịch dò. Tracker ghép tham lam và lượt bỏ dò có thể làm mất ID hoặc mất lượt qua vạch. '
              'Các chế độ dùng lượng tính toán khác nhau, cần đọc đồng thời số lượt detector và số đếm.')
    paragraph('Inference time đo lời gọi ONNX Runtime. FPS đầu ra đo số frame hoàn thành trên thời gian thực của vòng replay. '
              'Độ trễ tính từ mốc phát dự kiến đến khi ImageView.onDraw hoàn tất. Đồng hồ dùng elapsedRealtimeNanos trên thiết bị. '
              'Luồng màn hình QDC truyền về Windows nằm ngoài phép đo này.')

    doc.add_page_break()
    doc.add_heading('Minh họa và sản phẩm nộp',level=1)
    candidates = [args.screenshot] if args.screenshot else list(args.runs.glob('every-*/screen.png'))
    if not candidates:
        raise ValueError('Need a screenshot from an every-frame QDC run.')
    args.figure_dir.mkdir(parents=True,exist_ok=True)
    image = Image.open(candidates[0]).convert('RGB')
    crop = image.crop((0,round(image.height*.36),image.width,round(image.height*.92)))
    figure = args.figure_dir/'report-screen.png'
    crop.save(figure)
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.add_run().add_picture(str(figure),width=Inches(2.25))
    doc.add_paragraph('Vùng video và bộ đếm, trích ảnh màn hình APK chạy trên QDC.',style='Caption')
    table(['Sản phẩm','Vị trí trong bộ nộp'],[
        ('Source code','Repo GitHub huyducnguyen0/motoedge-rt-buoi6'),
        ('Model','models/yolo26n.onnx và SHA-256 trong model card'),
        ('README và hướng dẫn','README.md, docs/LEARNING.md, docs/QDC.md'),
        ('Video demo','demo/MotoEdgeRT_Demo.mp4, thời lượng 2 phút 30 giây'),
        ('Báo cáo','report/BaoCao_MotoEdgeRT.docx và bản PDF'),
        ('Ứng dụng','app/MotoEdgeRT-0.3.0-debug.apk'),
    ],[1.25,5.25])
    paragraph('Mã nguồn, log gốc và hướng dẫn tái lập được lưu cùng phiên bản trên GitHub.', '[[FN_CODE]]')
    doc.add_heading('Giới hạn và hướng cải thiện',level=1)
    paragraph('Bản triển khai đã xác nhận inference, logic đếm và giao diện trên Android QDC. '
              'Mẫu clip còn nhỏ và thấp độ phân giải. Các trường hợp xe sát nhau, che khuất và ID bị đổi '
              'cần được đánh giá thêm với nhãn thật. Chính sách thích nghi là luật thử nghiệm và có thể làm giảm số lượt được phát hiện. '
              'Hướng tiếp theo là tracker tham chiếu, clip giữ riêng, đối chứng cùng ngân sách và backend GPU/DSP/NPU phù hợp.')
    doc.core_properties.title = 'MotoEdge RT - Báo cáo bài tập buổi 6'
    doc.core_properties.subject = 'Computer Vision on Edge AI'
    doc.core_properties.author = 'Nguyễn Huy Đức'
    args.output.parent.mkdir(parents=True,exist_ok=True)
    doc.save(args.output)
    print(args.output)


if __name__ == '__main__':
    main()
