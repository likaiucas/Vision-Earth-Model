import java.nio.ByteBuffer;
import java.nio.ByteOrder;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;
import java.util.Scanner;
import java.util.Locale;

import com.jogamp.common.nio.Buffers;
import org.osm2world.O2WConverter;
import org.osm2world.conversion.O2WConfig;
import org.osm2world.math.VectorXYZ;
import org.osm2world.osm.creation.OSMDataReaderView;
import org.osm2world.osm.creation.OSMFileReader;
import org.osm2world.output.common.rendering.MutableCamera;
import org.osm2world.output.common.rendering.PerspectiveProjection;
import org.osm2world.output.image.ImageExporter;
import org.osm2world.output.image.ImageOutputFormat;
import org.osm2world.scene.Scene;
import org.osm2world.scene.color.Color;
import org.osm2world.scene.material.Material;
import org.osm2world.scene.material.DefaultMaterials;
import org.osm2world.scene.mesh.MeshWithMetadata;
import org.osm2world.output.jogl.JOGLOutput;
import org.osm2world.util.Resolution;

/** Single-process offscreen capture used by aerial_render.py. */
class AerialFrames {
    enum Label {
        BUILDING(224, 97, 77), ROAD(246, 204, 95), RAIL(175, 128, 237),
        WATER(58, 139, 221), VEGETATION(81, 179, 105), PAVED(173, 173, 173),
        TERRAIN(126, 102, 77), OTHER(237, 237, 237);

        final Material material;

        Label(int r, int g, int b) {
            material = new Material(Material.Interpolation.FLAT, new Color(r, g, b));
        }
    }

    static Label label(MeshWithMetadata.MeshMetadata metadata) {
        var type = metadata.modelClass();
        String kind = type == null ? "" : type.getName();
        var element = metadata.mapElement();
        var tags = element == null ? org.osm2world.map_data.data.TagSet.of() : element.getTags();
        if (kind.contains(".building.") || (tags.containsKey("building") && !tags.contains("building", "no"))
                || (tags.containsKey("building:part") && !tags.contains("building:part", "no"))) {
            return Label.BUILDING;
        }
        if (kind.contains("RailwayModule") || tags.containsKey("railway")) return Label.RAIL;
        if (tags.contains("highway", "pedestrian") && (tags.contains("area", "yes")
                || element instanceof org.osm2world.map_data.data.MapArea)) return Label.PAVED;
        if (kind.contains("RoadModule") || tags.containsKey("highway")) return Label.ROAD;
        if (kind.contains("WaterModule") || tags.contains("natural", "water")
                || tags.containsKey("waterway")) return Label.WATER;
        if (kind.contains("TreeModule") || kind.contains("ForestModule") || kind.contains("VegetationModule")
                || tags.contains("natural", "wood") || tags.contains("landuse", "forest")
                || tags.contains("landuse", "grass") || tags.contains("natural", "grassland")
                || tags.contains("natural", "scrub") || tags.contains("leisure", "park")
                || tags.contains("surface", "grass")) return Label.VEGETATION;
        if (kind.contains("ParkingModule") || tags.contains("surface", "asphalt")
                || tags.contains("surface", "paving_stones") || tags.contains("surface", "concrete")
                || tags.contains("man_made", "pier") || tags.contains("amenity", "parking")) return Label.PAVED;
        if (kind.contains("SurfaceAreaModule") || kind.contains("GolfModule")) return Label.TERRAIN;
        return Label.OTHER;
    }

    static void drawLabels(JOGLOutput output, Scene scene, O2WConfig config) {
        output.setGlobalLightingParameters(null);
        for (var tagged : scene.getMeshesWithMetadata(config)) {
            var mesh = tagged.mesh();
            if (!mesh.lodRange.contains(config.lod())) continue;
            var geometry = mesh.geometry.asTriangles();
            output.drawTriangles(label(tagged.metadata()).material, geometry.triangles,
                    geometry.normalData.normals(), List.of());
        }
    }

    public static void main(String[] args) throws Exception {
        Class.forName("org.osm2world.console.OSM2World");
        Path output = Path.of(args[1]);
        int width = Integer.parseInt(args[2]);
        int height = Integer.parseInt(args[3]);
        double fovy = Double.parseDouble(args[4]);
        double near = Double.parseDouble(args[5]);
        double far = Double.parseDouble(args[6]);
        boolean semantic = args.length > 7 && "semantic".equals(args[7]);
        Double groundFill = args.length > 8 ? Double.valueOf(args[8]) : null;
        var config = new O2WConfig(Map.of("lod", 4, "renderUnderground", false, "msaa", 0));
        var converter = new O2WConverter();
        converter.setConfig(config);
        var scene = converter.convert(new OSMDataReaderView(new OSMFileReader(Path.of(args[0]).toFile())), null, null);
        var map = scene.getMapProjection();
        var projection = new PerspectiveProjection((double) width / height, fovy, near, far);
        var exporter = ImageExporter.create(config, scene.getBoundary(), outputTarget -> {
            if (semantic) drawLabels(outputTarget, scene, config);
            else outputTarget.outputScene(scene, true);
            if (groundFill != null) {
                var ground = scene.getBoundary().polygonXZ().getTriangulation().stream()
                        .map(triangle -> triangle.makeCounterclockwise().xyz(groundFill))
                        .toList();
                Material material = semantic ? Label.TERRAIN.material
                        : new Material(Material.Interpolation.FLAT, DefaultMaterials.TERRAIN_DEFAULT.get(config).color());
                outputTarget.drawTriangles(material, ground, List.of());
            }
        }, new Resolution(width, height), false);
        var depth = Buffers.newDirectFloatBuffer(width * height);
        var packed = ByteBuffer.allocate(width * height * 2).order(ByteOrder.LITTLE_ENDIAN);
        int foregroundPixels = 0;
        try (var input = new Scanner(System.in).useLocale(Locale.ROOT);
             var poses = Files.newBufferedWriter(output.resolve("projected.csv"));
             var depthFile = Files.newOutputStream(output.resolve("depth.raw"))) {
            poses.write(map.getOrigin().lat + "," + map.getOrigin().lon + "\n");
            for (int frame = 0; input.hasNextDouble(); frame++) {
                VectorXYZ eye = map.toXZ(input.nextDouble(), input.nextDouble()).xyz(input.nextDouble());
                VectorXYZ target = map.toXZ(input.nextDouble(), input.nextDouble()).xyz(input.nextDouble());
                var camera = new MutableCamera();
                if (eye.x == target.x && eye.z == target.z) {
                    camera.setCamera(eye, target, new VectorXYZ(0, 0, 1));
                } else {
                    camera.setCamera(eye, target);
                }
                var rgb = output.resolve(String.format(Locale.ROOT, "%06d.png", frame));
                if (semantic) {
                    exporter.writeImageFile(rgb.toFile(), ImageOutputFormat.PNG, width, height, camera, projection);
                    continue;
                }
                exporter.writeImageFileWithDepth(rgb.toFile(), width, height, camera, projection, depth);
                packed.clear();
                for (int y = height - 1; y >= 0; y--) {
                    for (int x = 0; x < width; x++) {
                        float d = depth.get(y * width + x);
                        if (d >= 1 || !Float.isFinite(d)) {
                            packed.putShort((short) 0xffff);
                        } else {
                            double meters = near * far / (far - d * (far - near));
                            packed.putShort((short) Math.round(meters * 10));
                            foregroundPixels++;
                        }
                    }
                }
                depthFile.write(packed.array());
                for (VectorXYZ v : new VectorXYZ[] {eye, target, camera.up()}) {
                    poses.write(v.x + "," + v.y + "," + v.z + ",");
                }
                poses.write("\n");
            }
            if (!semantic && foregroundPixels == 0) throw new IllegalStateException("Depth buffer contains only background");
        } finally {
            exporter.freeResources();
        }
    }
}
