package vn.motoedge.rt;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** Phần xử lý thuần Java, dùng được trong kiểm tra trên Windows và trong APK. */
public final class Core {
    private Core() {}

    public static final class Detection {
        public final int classId;
        public final float confidence;
        public final double[] box;

        public Detection(int classId, float confidence, double[] box) {
            this.classId = classId;
            this.confidence = confidence;
            this.box = box;
        }
    }

    public static double iou(double[] a, double[] b) {
        double intersection = Math.max(0, Math.min(a[2], b[2]) - Math.max(a[0], b[0]))
                * Math.max(0, Math.min(a[3], b[3]) - Math.max(a[1], b[1]));
        double areaA = Math.max(0, a[2] - a[0]) * Math.max(0, a[3] - a[1]);
        double areaB = Math.max(0, b[2] - b[0]) * Math.max(0, b[3] - b[1]);
        return intersection / Math.max(1e-6, areaA + areaB - intersection);
    }

    public static boolean vehicle(int classId) {
        return classId == 1 || classId == 2 || classId == 3 || classId == 5 || classId == 6 || classId == 7;
    }

    public static List<Detection> decode(float[] raw, int candidates, int width, int height,
                                          int left, int top, double scaleX, double scaleY,
                                          boolean motorcyclesOnly) {
        if (raw.length != 84 * candidates) throw new IllegalArgumentException("Expected output [1,84,N]");
        List<Detection> eligible = new ArrayList<>();
        for (int i = 0; i < candidates; i++) {
            int classId = 0;
            float confidence = raw[4 * candidates + i];
            for (int c = 1; c < 80; c++) {
                float score = raw[(4 + c) * candidates + i];
                if (score > confidence) {
                    classId = c;
                    confidence = score;
                }
            }
            if (confidence <= 0.25f || !vehicle(classId) || (motorcyclesOnly && classId != 3)) continue;
            double x = raw[i], y = raw[candidates + i];
            double w = raw[2 * candidates + i], h = raw[3 * candidates + i];
            double[] box = {x - w / 2, y - h / 2, x + w / 2, y + h / 2};
            if (w > 0 && h > 0 && Double.isFinite(x + y + w + h)) {
                eligible.add(new Detection(classId, confidence, box));
            }
        }
        eligible.sort(Comparator.comparingDouble((Detection d) -> d.confidence).reversed());
        List<Detection> kept = new ArrayList<>();
        for (Detection candidate : eligible) {
            boolean suppressed = false;
            for (Detection selected : kept) {
                if (candidate.classId == selected.classId && iou(candidate.box, selected.box) > 0.5) {
                    suppressed = true;
                    break;
                }
            }
            if (!suppressed) kept.add(candidate);
        }
        List<Detection> mapped = new ArrayList<>();
        for (Detection detection : kept) {
            double[] b = detection.box;
            double[] box = {
                Math.max(0, Math.min(width, (b[0] - left) / scaleX)),
                Math.max(0, Math.min(height, (b[1] - top) / scaleY)),
                Math.max(0, Math.min(width, (b[2] - left) / scaleX)),
                Math.max(0, Math.min(height, (b[3] - top) / scaleY))
            };
            if (box[0] < box[2] && box[1] < box[3]) {
                mapped.add(new Detection(detection.classId, detection.confidence, box));
            }
        }
        return mapped;
    }

    public static final class Track {
        public final int id;
        public final int classId;
        public double[] box;
        double[] observedBox;
        double[] velocity = new double[4];
        public double lastObserved;
        double time;
        public int hits = 1;
        public boolean observed = true;
        int side;
        int countedDirections;

        Track(int id, Detection detection, double timestamp) {
            this.id = id;
            classId = detection.classId;
            box = detection.box.clone();
            observedBox = box.clone();
            lastObserved = time = timestamp;
        }
    }

    private record Match(double score, int track, int detection) {}

    public static final class Tracker {
        public final List<Track> tracks = new ArrayList<>();
        int nextId = 1;

        public List<Track> update(List<Detection> detections, double timestamp) {
            tracks.removeIf(t -> timestamp - t.lastObserved > 0.8);
            for (Track track : tracks) {
                for (int i = 0; i < 4; i++) track.box[i] += track.velocity[i] * (timestamp - track.time);
                track.time = timestamp;
                track.observed = false;
            }
            if (detections == null) return new ArrayList<>(tracks);
            List<Match> candidates = new ArrayList<>();
            for (int ti = 0; ti < tracks.size(); ti++) {
                Track track = tracks.get(ti);
                for (int di = 0; di < detections.size(); di++) {
                    Detection detection = detections.get(di);
                    if (detection.classId != track.classId) continue;
                    double[] a = track.box, b = detection.box;
                    double overlap = iou(a, b);
                    double distance = Math.hypot((a[0] + a[2] - b[0] - b[2]) / 2, (a[1] + a[3] - b[1] - b[3]) / 2);
                    double diagonal = Math.max(Math.hypot(a[2] - a[0], a[3] - a[1]), 1);
                    double areaRatio = (b[2] - b[0]) * (b[3] - b[1]) / Math.max((a[2] - a[0]) * (a[3] - a[1]), 1);
                    if (areaRatio >= 0.25 && areaRatio <= 4 && (overlap >= 0.1 || distance / diagonal <= 0.5)) {
                        candidates.add(new Match(overlap - distance / diagonal * 0.1, ti, di));
                    }
                }
            }
            candidates.sort(Comparator.comparingDouble(Match::score).thenComparingInt(Match::track)
                    .thenComparingInt(Match::detection).reversed());
            Set<Integer> usedTracks = new HashSet<>(), usedDetections = new HashSet<>();
            for (Match match : candidates) {
                if (usedTracks.contains(match.track) || usedDetections.contains(match.detection)) continue;
                Track track = tracks.get(match.track);
                double[] box = detections.get(match.detection).box;
                double dt = Math.max(timestamp - track.lastObserved, 1e-6);
                for (int i = 0; i < 4; i++) {
                    track.velocity[i] = 0.5 * track.velocity[i] + 0.5 * (box[i] - track.observedBox[i]) / dt;
                }
                track.box = box.clone();
                track.observedBox = box.clone();
                track.lastObserved = timestamp;
                track.observed = true;
                track.hits++;
                usedTracks.add(match.track);
                usedDetections.add(match.detection);
            }
            for (int di = 0; di < detections.size(); di++) {
                if (!usedDetections.contains(di)) tracks.add(new Track(nextId++, detections.get(di), timestamp));
            }
            List<Track> visible = new ArrayList<>();
            for (Track track : tracks) if (track.observed) visible.add(track);
            return visible;
        }
    }

    public static final class Counter {
        public final boolean vertical;
        public final double position;
        public int positive, negative;

        public Counter(boolean vertical, double position) {
            this.vertical = vertical;
            this.position = position;
        }

        public List<String> update(List<Track> tracks, int width, int height, double timestamp) {
            List<String> events = new ArrayList<>();
            for (Track track : tracks) {
                if (!track.observed) continue;
                double anchor = vertical ? (track.box[0] + track.box[2]) / 2 : track.box[3];
                double dimension = vertical ? width : height;
                double distance = anchor - position * dimension;
                if (Math.abs(distance) <= 0.01 * dimension + 1e-6) continue;
                int side = distance > 0 ? 1 : -1;
                int previous = track.side;
                track.side = side;
                if (previous == 0 || previous == side || track.hits < 2) continue;
                int bit = side > 0 ? 1 : 2;
                if ((track.countedDirections & bit) != 0) continue;
                track.countedDirections |= bit;
                if (side > 0) positive++; else negative++;
                events.add(timestamp + "," + track.id + "," + track.classId + "," + (side > 0 ? "positive" : "negative"));
            }
            return events;
        }
    }

    public static boolean shouldDetect(String mode, int frame, int lastDetection, double motion,
                                        List<Track> tracks, Counter counter, int width, int height) {
        int gap = frame - lastDetection;
        if (mode.equals("every")) return true;
        if (mode.equals("periodic")) return gap >= 3;
        boolean nearLine = false;
        for (Track track : tracks) {
            double anchor = counter.vertical ? (track.box[0] + track.box[2]) / 2 / width : track.box[3] / height;
            if (Math.abs(anchor - counter.position) < 0.08) nearLine = true;
        }
        return gap >= 6 || tracks.isEmpty() || motion > 8 || (nearLine && gap >= 2);
    }
}
