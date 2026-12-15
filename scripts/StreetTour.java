import java.io.BufferedWriter;
import java.io.IOException;
import java.io.OutputStreamWriter;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

import org.osm2world.O2WConverter;
import org.osm2world.conversion.O2WConfig;
import org.osm2world.math.VectorXYZ;
import org.osm2world.math.VectorXZ;
import org.osm2world.math.shapes.SimplePolygonXZ;
import org.osm2world.math.shapes.TriangleXYZ;
import org.osm2world.osm.creation.OSMFileReader;
import org.osm2world.output.common.rendering.MutableCamera;
import org.osm2world.output.common.rendering.PerspectiveProjection;
import org.osm2world.output.image.ImageExporter;
import org.osm2world.output.image.ImageOutputFormat;
import org.osm2world.scene.color.Color;
import org.osm2world.scene.Scene;
import org.osm2world.scene.material.Material;
import org.osm2world.scene.mesh.MeshWithMetadata;
import org.osm2world.util.Resolution;

/** Offscreen capture of an OSM scene and original, animated street actors. */
class StreetTour {

    record Part(Material material, List<TriangleXYZ> faces) {}
    record Actor(String id, String label, VectorXYZ anchor, double yaw, List<Part> model) {}
    record Frame(VectorXYZ eye, VectorXYZ lookAt, VectorXYZ anchor, double yaw, double distance) {}

    static final Material RUBBER = color(29, 32, 37);
    static final Material METAL = color(179, 197, 211);
    static final Material GLASS = color(51, 79, 100);
    static final Material CAR = color(36, 97, 166);
    static final Material SHIRT = color(235, 118, 46);
    static final Material PANTS = color(37, 48, 68);
    static final Material SKIN = color(198, 145, 104);
    static final Material BIKE = color(43, 155, 135);

    static Material color(int r, int g, int b) {
        return new Material(Material.Interpolation.FLAT, new Color(r, g, b)).makeDoubleSided();
    }

    static void box(List<Part> parts, Material m, double x, double y, double z, double w, double h, double l) {
        var v = new VectorXYZ[8];
        for (int i = 0; i < 8; i++) {
            v[i] = new VectorXYZ(x + ((i & 1) == 0 ? -w : w) / 2,
                    y + ((i & 2) == 0 ? -h : h) / 2, z + ((i & 4) == 0 ? -l : l) / 2);
        }
        int[][] faces = {{0, 2, 3, 1}, {4, 5, 7, 6}, {0, 4, 6, 2},
                {1, 3, 7, 5}, {0, 1, 5, 4}, {2, 6, 7, 3}};
        var triangles = new ArrayList<TriangleXYZ>();
        for (var f : faces) {
            triangles.add(new TriangleXYZ(v[f[0]], v[f[1]], v[f[2]]));
            triangles.add(new TriangleXYZ(v[f[0]], v[f[2]], v[f[3]]));
        }
        parts.add(new Part(m, triangles));
    }

    static void tube(List<Part> parts, Material m, VectorXYZ a, VectorXYZ b, double radius, int sides) {
        var axis = b.subtract(a).normalize();
        var side = axis.cross(Math.abs(axis.y) < .9 ? new VectorXYZ(0, 1, 0) : new VectorXYZ(1, 0, 0)).normalize();
        var up = axis.cross(side);
        var faces = new ArrayList<TriangleXYZ>();
        for (int i = 0; i < sides; i++) {
            double t = 2 * Math.PI * i / sides, s = 2 * Math.PI * (i + 1) / sides;
            var p = side.mult(radius * Math.cos(t)).add(up.mult(radius * Math.sin(t)));
            var q = side.mult(radius * Math.cos(s)).add(up.mult(radius * Math.sin(s)));
            faces.add(new TriangleXYZ(a.add(p), a.add(q), b.add(q)));
            faces.add(new TriangleXYZ(a.add(p), b.add(q), b.add(p)));
            faces.add(new TriangleXYZ(a, a.add(q), a.add(p)));
            faces.add(new TriangleXYZ(b, b.add(p), b.add(q)));
        }
        parts.add(new Part(m, faces));
    }

    static VectorXYZ spherePoint(VectorXYZ c, double r, double lat, double lon) {
        return c.add(new VectorXYZ(r * Math.cos(lat) * Math.cos(lon), r * Math.sin(lat),
                r * Math.cos(lat) * Math.sin(lon)));
    }

    static void sphere(List<Part> parts, Material m, VectorXYZ center, double radius) {
        var faces = new ArrayList<TriangleXYZ>();
        for (int i = 0; i < 8; i++) {
            double a = Math.PI * (i / 8.0 - .5), b = Math.PI * ((i + 1) / 8.0 - .5);
            for (int j = 0; j < 16; j++) {
                double u = 2 * Math.PI * j / 16, v = 2 * Math.PI * (j + 1) / 16;
                var p = spherePoint(center, radius, a, u);
                var q = spherePoint(center, radius, a, v);
                var r = spherePoint(center, radius, b, v);
                var s = spherePoint(center, radius, b, u);
                if (i > 0) faces.add(new TriangleXYZ(p, q, r));
                if (i < 7) faces.add(new TriangleXYZ(p, r, s));
            }
        }
        parts.add(new Part(m, faces));
    }

    static List<Part> car(Material paint) {
        var parts = new ArrayList<Part>();
        box(parts, paint, 0, .57, 0, 1.82, .62, 4.23);
        box(parts, paint, 0, .89, 1.2, 1.76, .15, 1.66);
        box(parts, GLASS, 0, 1.13, -.33, 1.57, .52, 2.13);
        box(parts, paint, 0, 1.42, -.33, 1.59, .1, 2.15);
        box(parts, RUBBER, 0, .37, -2.12, 1.82, .15, .08);
        box(parts, RUBBER, 0, .39, 2.12, 1.82, .15, .08);
        for (double x : List.of(-.86, .86)) {
            for (double z : List.of(-1.36, 1.36)) {
                tube(parts, RUBBER, new VectorXYZ(x - .14, .34, z),
                        new VectorXYZ(x + .14, .34, z), .34, 14);
                tube(parts, METAL, new VectorXYZ(x - .15, .34, z),
                        new VectorXYZ(x + .15, .34, z), .19, 12);
            }
            box(parts, new Material(Material.Interpolation.FLAT, Color.RED), x * .78, .73, -2.119, .28, .12, .055);
            box(parts, METAL, x * .78, .77, 2.119, .30, .12, .06);
            box(parts, paint, x * 1.16, 1.04, .49, .16, .10, .19);
        }
        return parts;
    }

    static List<Part> train(Material trim) {
        var parts = new ArrayList<Part>();
        for (double center : List.of(-8.5, -26.1)) {
            box(parts, METAL, 0, 1.94, center, 2.82, 2.80, 17.0);
            box(parts, trim, 0, 1.02, center, 2.86, .50, 17.02);
            box(parts, RUBBER, 0, .63, center, 2.3, .38, 16.3);
            box(parts, METAL, 0, 3.38, center, 2.53, .23, 16.6);
            for (double side : List.of(-1.0, 1.0)) {
                for (int window = -3; window <= 3; window++) {
                    double z = center + 2.19 * window;
                    box(parts, GLASS, side * 1.412, 2.38, z, .035, .96, 1.45);
                }
                for (double bogie : List.of(-5.75, 5.75)) {
                    for (double axle : List.of(-.9, .9)) {
                        double z = center + bogie + axle;
                        tube(parts, RUBBER, at(side * .61, .43, z), at(side * .83, .43, z), .43, 14);
                    }
                }
            }
        }
        box(parts, GLASS, 0, 2.49, .02, 2.19, .92, .065);
        for (double x : List.of(-.91, .91)) {
            box(parts, color(255, 238, 186), x, 1.38, .05, .28, .20, .07);
        }
        box(parts, RUBBER, 0, 1.15, -17.30, 1.80, 1.45, .70);
        return parts;
    }

    static VectorXYZ at(double x, double y, double z) {
        return new VectorXYZ(x, y, z);
    }

    static List<VectorXZ> platformEdge(Scene scene, String id) {
        return scene.getMapData().getMapWays().stream().filter(way -> way.getId() == Long.parseLong(id))
                .findFirst().orElseThrow().getNodes().stream().map(node -> node.getPos()).toList();
    }

    static Actor platform(Scene scene, String firstEdge, String secondEdge, double height) {
        var start = platformEdge(scene, firstEdge);
        var end = platformEdge(scene, secondEdge);
        if (start.getLast().distanceTo(end.getLast()) < start.getLast().distanceTo(end.getFirst())) {
            end = end.reversed();
        }
        var outline = new ArrayList<>(start);
        outline.addAll(end);
        outline.add(outline.getFirst());
        var polygon = new SimplePolygonXZ(outline);
        var faces = new ArrayList<>(polygon.getTriangulation().stream().map(tri -> tri.xyz(height)).toList());
        for (var edge : polygon.getSegments()) {
            faces.add(new TriangleXYZ(edge.p1.xyz(0), edge.p2.xyz(0), edge.p2.xyz(height)));
            faces.add(new TriangleXYZ(edge.p1.xyz(0), edge.p2.xyz(height), edge.p1.xyz(height)));
        }
        return new Actor("platform-11-12", "platform", at(0, 0, 0), 0,
                List.of(new Part(color(150, 151, 149), faces)));
    }

    static List<Part> bicycle(double distance) {
        var parts = new ArrayList<Part>();
        for (double z : List.of(-.63, .66)) {
            var hub = at(0, .33, z);
            double spin = distance / .314;
            for (int i = 0; i < 16; i++) {
                double a = spin + i * Math.PI / 8, b = a + Math.PI / 8;
                var p = hub.add(at(0, .314 * Math.cos(a), .314 * Math.sin(a)));
                var q = hub.add(at(0, .314 * Math.cos(b), .314 * Math.sin(b)));
                tube(parts, RUBBER, p, q, .025, 6);
                if (i % 2 == 0) tube(parts, METAL, hub, p, .009, 4);
            }
        }
        var crank = at(0, .43, -.05);
        var seat = at(0, .97, -.27);
        var fork = at(0, .91, .43);
        tube(parts, BIKE, crank, seat, .033, 8);
        tube(parts, BIKE, seat, fork, .034, 8);
        tube(parts, BIKE, crank, fork, .039, 8);
        tube(parts, BIKE, crank, at(0,.33,-.63), .025, 8);
        tube(parts, BIKE, seat, at(0,.33,-.63), .024, 8);
        tube(parts, METAL, fork, at(0,.33,.66), .027, 8);
        tube(parts, METAL, at(-.28,1.02,.47), at(.28,1.02,.47), .025, 8);
        tube(parts, METAL, fork, at(0,1.02,.47), .023, 8);
        box(parts, RUBBER, 0, .98, -.29, .18, .06, .27);
        return parts;
    }

    static List<Part> person(double distance, boolean seated, Material shirt) {
        var parts = new ArrayList<Part>();
        double cycle = distance * (seated ? 3.7 : 6.8);
        var hip = seated ? at(0, 1.02, -.26) : at(0, .93 + .035 * Math.abs(Math.sin(cycle)), 0);
        var shoulder = seated ? at(0, 1.4, .06) : hip.add(at(0, .50, 0));
        tube(parts, shirt, hip, shoulder, .18, 10);
        sphere(parts, SKIN, shoulder.add(seated ? at(0,.19,.05) : at(0,.20,0)), .118);
        if (seated) sphere(parts, CAR, shoulder.add(at(0,.242,.045)), .124);
        for (double side : List.of(-1.0, 1.0)) {
            double swing = side * Math.sin(cycle);
            var upperLeg = hip.add(at(side * .10, 0, 0));
            var foot = seated ? at(side * .15, .42 + .14 * swing, -.04 + .16 * side * Math.cos(cycle))
                    : at(side * .12, .07 + Math.max(0, swing) * .15, .37 * swing);
            var knee = upperLeg.add(foot).mult(.5).add(at(0, 0, seated ? .16 : .065));
            tube(parts, PANTS, upperLeg, knee, .071, 8);
            tube(parts, PANTS, knee, foot, .055, 8);
            box(parts, RUBBER, foot.x, foot.y - .025, foot.z + .06, .10, .08, .20);
            var arm = shoulder.add(at(side * .18, -.035, 0));
            var hand = seated ? at(side * .26, 1.03, .47) : arm.add(at(side * .04, -.47, -.23 * swing));
            var elbow = arm.add(hand).mult(.5).add(at(side * .018, -.024, -.06));
            tube(parts, shirt, arm, elbow, .050, 8);
            tube(parts, SKIN, elbow, hand, .038, 8);
        }
        return parts;
    }

    static List<Part> atomium() {
        var parts = new ArrayList<Part>();
        var positions = new VectorXYZ[8];
        var center = at(0, 51, 0);
        for (int i = 0; i < 8; i++) {
            int a = (i & 1) == 0 ? -1 : 1, b = (i & 2) == 0 ? -1 : 1, c = (i & 4) == 0 ? -1 : 1;
            double scale = 42 / Math.sqrt(3);
            positions[i] = at(scale * (a - b) / Math.sqrt(2), 51 + 14 * (a + b + c),
                    scale * (a + b - 2 * c) / Math.sqrt(6));
            sphere(parts, METAL, positions[i], 9);
            tube(parts, METAL, center, positions[i], 1.65, 12);
        }
        for (int i = 0; i < 8; i++) for (int j = i + 1; j < 8; j++) {
            if (Integer.bitCount(i ^ j) == 1) tube(parts, METAL, positions[i], positions[j], 1.65, 12);
        }
        sphere(parts, METAL, center, 9);
        tube(parts, METAL, at(0,0,0), at(0,7,0), 13, 24);
        return parts;
    }

    static VectorXYZ world(VectorXYZ local, Actor actor) {
        double c = Math.cos(actor.yaw), s = Math.sin(actor.yaw);
        return actor.anchor.add(at(local.x * c + local.z * s, local.y, -local.x * s + local.z * c));
    }

    static List<Actor> actors(String mode, Frame frame) {
        if ("drive".equals(mode)) return List.of(new Actor("vehicle-01", "car", frame.anchor, frame.yaw, car(CAR)));
        if ("cycle".equals(mode)) return List.of(
                new Actor("bicycle-01", "bicycle", frame.anchor, frame.yaw, bicycle(frame.distance)),
                new Actor("rider-01", "person", frame.anchor, frame.yaw, person(frame.distance, true, SHIRT)));
        return List.of(new Actor("walker-01", "person", frame.anchor, frame.yaw, person(frame.distance, false, SHIRT)));
    }

    static class Box {
        double x = Double.POSITIVE_INFINITY, y = x, z = x;
        double X = Double.NEGATIVE_INFINITY, Y = X, Z = X;
        void add(VectorXYZ v) {
            x = Math.min(x, v.x); y = Math.min(y, v.y); z = Math.min(z, v.z);
            X = Math.max(X, v.x); Y = Math.max(Y, v.y); Z = Math.max(Z, v.z);
        }
        @Override public String toString() { return x+","+y+","+z+","+X+","+Y+","+Z; }
    }

    static String vector(VectorXYZ v) { return v.x+","+v.y+","+v.z; }

    static String label(MeshWithMetadata.MeshMetadata m) {
        String k = m.modelClass() == null ? "" : m.modelClass().getName();
        if (k.contains(".building.")) return "building";
        if (k.contains("RailwayModule")) return "rail";
        if (k.contains("RoadModule")) return "road";
        if (k.contains("WaterModule")) return "water";
        if (k.contains("TreeModule") || k.contains("ForestModule")) return "vegetation";
        if (k.contains("SurfaceAreaModule")) return "surface";
        return "other";
    }

    public static void main(String[] args) throws Exception {
        Class.forName("org.osm2world.console.OSM2World");
        var out = Path.of(args[1]);
        String mode = args[2];
        int width = Integer.parseInt(args[3]), height = Integer.parseInt(args[4]);
        boolean customAtomium = "drive".equals(mode);
        var config = new O2WConfig(Map.of("lod",4,"renderUnderground",false,
                "msaa",0,"backgroundColor","#b9d9ef"));
        var converter = new O2WConverter();
        converter.setConfig(config);
        var scene = converter.convert(new OSMFileReader(Path.of(args[0]).toFile()),null,null);
        var map = scene.getMapProjection();
        var landmark = map.toXZ(Double.parseDouble(args[5]), Double.parseDouble(args[6])).xyz(0);
        var monument = new Actor("atomium-01", "landmark", landmark, .3, customAtomium ? atomium() : List.of());
        var staticModels = new ArrayList<Actor>();
        if (customAtomium) staticModels.add(monument);
        if (args.length > 7) staticModels.add(platform(scene, args[7], args[8], Double.parseDouble(args[9])));
        var staticMeshes = scene.getMeshesWithMetadata(config).stream().filter(m -> m.mesh().lodRange.contains(config.lod()))
                .filter(m -> !customAtomium || !isAtomiumEnvelope(m)).toList();
        var maps = new LinkedHashMap<String, Box>();
        try (var zip = new ZipOutputStream(Files.newOutputStream(out.resolve("static-scene.zip")))) {
            zip.putNextEntry(new ZipEntry("static-scene.obj"));
            var geometry = new BufferedWriter(new OutputStreamWriter(zip, StandardCharsets.UTF_8));
            int unique = 0, vertex = 1;
            for (var mesh : staticMeshes) {
                var md = mesh.metadata();
                var element = md.mapElement();
                String name = (element != null ? "osm-" + element : "mesh-" + (++unique)) + "|" + label(md);
                var triangles = mesh.mesh().geometry.asTriangles().triangles;
                if (triangles.isEmpty()) continue;
                geometry.write("g " + name.replace('|', '/') + "\n");
                var box = maps.computeIfAbsent(name, k -> new Box());
                for (var triangle : triangles) {
                    vertex = writeFace(geometry, vertex, triangle.v1, triangle.v2, triangle.v3);
                    box.add(triangle.v1);
                    box.add(triangle.v2);
                    box.add(triangle.v3);
                }
            }
            for (var model : staticModels) {
                geometry.write("g " + model.id + "/" + model.label + "\n");
                for (var part : model.model) for (var triangle : part.faces) {
                    vertex = writeFace(geometry, vertex, world(triangle.v1, model),
                            world(triangle.v2, model), world(triangle.v3, model));
                }
            }
            geometry.flush();
        }
        try (var records = Files.newBufferedWriter(out.resolve("static-boxes.txt"))) {
            records.write(map.getOrigin().lat + "," + map.getOrigin().lon + "\n");
            for (var entry : maps.entrySet()) records.write(entry.getKey()+"|"+entry.getValue()+"\n");
            for (var model : staticModels) {
                records.write(model.id+"|"+model.label+"|"+boxFor(model, true)+"\n");
            }
        }
        var active = new ArrayList<Actor>();
        var exporter = ImageExporter.create(config, scene.getBoundary(), target -> {
            for (var mesh : staticMeshes) target.drawMesh(mesh);
            for (var model : staticModels) draw(target, model);
            for (var actor : active) draw(target, actor);
        }, new Resolution(width,height),true);
        var projection = new PerspectiveProjection((double)width/height, 52, .25, 1500);
        try (var input = new Scanner(System.in).useLocale(Locale.ROOT);
             var lab = Files.newBufferedWriter(out.resolve("frame-boxes.txt"))) {
            for (int i=0; input.hasNextDouble(); i++) {
                var eye = map.toXZ(input.nextDouble(), input.nextDouble()).xyz(input.nextDouble());
                var target = map.toXZ(input.nextDouble(), input.nextDouble()).xyz(input.nextDouble());
                var anchor = map.toXZ(input.nextDouble(), input.nextDouble()).xyz(input.nextDouble());
                double yaw = input.nextDouble(), distance = input.nextDouble();
                var camera = new MutableCamera();
                camera.setCamera(eye,target);
                active.clear();
                active.addAll(actors(mode,new Frame(eye,target,anchor,yaw,distance)));
                int trafficCount = input.nextInt();
                for (int j = 0; j < trafficCount; j++) {
                    String id = input.next(), activity = input.next();
                    int rgb = Integer.parseInt(input.next(), 16);
                    var paint = color(rgb >> 16, (rgb >> 8) & 255, rgb & 255);
                    var position = map.toXZ(input.nextDouble(), input.nextDouble()).xyz(input.nextDouble());
                    double heading = input.nextDouble(), travelled = input.nextDouble();
                    switch (activity) {
                        case "drive" -> active.add(new Actor(id, "car", position, heading, car(paint)));
                        case "train" -> active.add(new Actor(id, "train", position, heading, train(paint)));
                        case "walk" -> active.add(new Actor(id, "person", position, heading,
                                person(travelled, false, paint)));
                        case "cycle" -> {
                            active.add(new Actor(id + "-bike", "bicycle", position, heading, bicycle(travelled)));
                            active.add(new Actor(id, "person", position, heading, person(travelled, true, paint)));
                        }
                        default -> throw new IllegalArgumentException("Unsupported activity: " + activity);
                    }
                }
                if (i == 0) {
                    for (var actor : active) writeObj(out, actor);
                    if (customAtomium) writeObj(out, monument);
                }
                exporter.writeImageFile(out.resolve(String.format(Locale.ROOT,"%04d.png",i)).toFile(),
                        ImageOutputFormat.PNG,width,height,camera,projection);
                lab.write("camera|"+vector(eye)+"|"+vector(target)+"|"+vector(camera.up())+"\n");
                for (var actor : active) {
                    lab.write(actor.id+"|"+actor.label+"|"+vector(actor.anchor)+"|"+actor.yaw
                            +"|"+boxFor(actor,false)+"|"+boxFor(actor,true)+"\n");
                }
                if (i==0 || i%24==23) System.out.println("frame "+i);
            }
        } finally {
            exporter.freeResources();
        }
    }

    static Box boxFor(Actor actor, boolean inWorld) {
        var box = new Box();
        actor.model.forEach(p -> p.faces.forEach(t -> {
            for (var v : List.of(t.v1,t.v2,t.v3)) box.add(inWorld ? world(v,actor) : v);
        }));
        return box;
    }

    static void draw(org.osm2world.output.CommonTarget target, Actor actor) {
        for (var part : actor.model) {
            target.drawTriangles(part.material, part.faces.stream().map(t -> new TriangleXYZ(
                    world(t.v1, actor), world(t.v2, actor), world(t.v3, actor))).toList(), List.of());
        }
    }

    static void writeObj(Path out, Actor actor) throws java.io.IOException {
        try (var writer = Files.newBufferedWriter(out.resolve(actor.id + ".obj"))) {
            int index = 1;
            for (var part : actor.model) for (var triangle : part.faces) {
                index = writeFace(writer, index, triangle.v1, triangle.v2, triangle.v3);
            }
        }
    }

    static int writeFace(BufferedWriter writer, int index, VectorXYZ a, VectorXYZ b, VectorXYZ c)
            throws IOException {
        for (var vertex : List.of(a, b, c)) {
            writer.write("v " + vertex.x + " " + vertex.y + " " + vertex.z + "\n");
        }
        writer.write("f " + index + " " + (index + 1) + " " + (index + 2) + "\n");
        return index + 3;
    }

    static boolean isAtomiumEnvelope(MeshWithMetadata m) {
        var element = m.metadata().mapElement();
        if (element == null) return false;
        var tags = element.getTags();
        return tags.contains("name", "Atomium") && ("building".equals(label(m.metadata()))
                || tags.contains("man_made", "tower"));
    }
}
