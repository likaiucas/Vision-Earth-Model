package org.osm2world.world.modules;

import static java.lang.Math.PI;
import static java.util.Arrays.asList;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertTrue;
import static org.osm2world.scene.material.DefaultMaterials.*;
import static org.osm2world.world.modules.RoadModule.findMatchingLanes;
import static org.osm2world.world.modules.RoadModule.getSurfaceForNode;

import java.util.List;
import java.util.Map;

import org.junit.Test;
import org.osm2world.O2WConverter;
import org.osm2world.conversion.O2WConfig;
import org.osm2world.map_data.creation.MapDataBuilder;
import org.osm2world.map_data.data.MapData;
import org.osm2world.map_data.data.MapNode;
import org.osm2world.map_data.data.TagSet;
import org.osm2world.map_elevation.data.GroundState;
import org.osm2world.math.VectorXZ;
import org.osm2world.world.modules.RoadModule.Lane;
import org.osm2world.world.modules.RoadModule.RoadPart;

public class RoadModuleTest {

	@Test
	public void testPedestrianPodiumKeepsFloorAttachment() {
		var builder = new MapDataBuilder();
		builder.createWayArea(List.of(builder.createNode(0, 0), builder.createNode(40, 0),
				builder.createNode(40, 40), builder.createNode(0, 40)),
				TagSet.of("building", "yes", "building:levels", "3"));
		var podium = builder.createWayArea(List.of(builder.createNode(5, 5), builder.createNode(15, 5),
				builder.createNode(15, 15), builder.createNode(5, 15)),
				TagSet.of("highway", "pedestrian", "area", "yes", "level", "2", "layer", "2"));
		var plaza = builder.createWayArea(List.of(builder.createNode(50, 5), builder.createNode(60, 5),
				builder.createNode(60, 15), builder.createNode(50, 15)),
				TagSet.of("highway", "pedestrian", "area", "yes"));

		var scene = new O2WConverter().convert(builder.build(), null);
		var road = podium.getRepresentations().stream().filter(RoadModule.RoadArea.class::isInstance)
				.findFirst().orElseThrow();
		assertEquals(GroundState.ATTACHED, road.getGroundState());
		assertTrue(!road.getGroundFootprint().isEmpty());
		assertTrue(scene.getMeshesWithMetadata(new O2WConfig()).stream()
				.anyMatch(mesh -> podium.equals(mesh.metadata().mapElement())));
		assertEquals(GroundState.ON, new RoadModule().new RoadArea(plaza).getGroundState());
	}

	@Test
	public void testSurfaceExportOfTransport() {
		var builder = new MapDataBuilder();
		var tunnel = builder.createWay(List.of(builder.createNode(0, 0), builder.createNode(0, 100)),
				TagSet.of("highway", "motorway", "tunnel", "yes", "layer", "-3"));
		var submerged = builder.createWay(List.of(builder.createNode(20, 0), builder.createNode(20, 100)),
				TagSet.of("railway", "rail", "location", "underwater"));
		var passage = builder.createWay(List.of(builder.createNode(40, 0), builder.createNode(40, 100)),
				TagSet.of("highway", "service", "tunnel", "building_passage", "layer", "-1"));
		var sunkenRoad = builder.createWay(List.of(builder.createNode(60, 0), builder.createNode(60, 100)),
				TagSet.of("highway", "residential", "layer", "-1"));
		var elevatedSubway = builder.createWay(List.of(builder.createNode(80, 0), builder.createNode(80, 100)),
				TagSet.of("railway", "subway", "bridge", "yes"));
		var station = builder.createWayArea(List.of(builder.createNode(110, 20), builder.createNode(130, 20),
				builder.createNode(130, 60), builder.createNode(110, 60)),
				TagSet.of("building", "transportation", "railway", "station", "location", "underground"));

		var scene = new O2WConverter().convert(builder.build(), null);
		var allMeshes = scene.getMeshesWithMetadata(new O2WConfig());
		var surfaceMeshes = scene.getMeshesWithMetadata(new O2WConfig(Map.of("renderUnderground", false)));
		for (var feature : List.of(tunnel, submerged, station)) {
			assertTrue(allMeshes.stream().anyMatch(mesh -> feature.equals(mesh.metadata().mapElement())));
			assertTrue(surfaceMeshes.stream().noneMatch(mesh -> feature.equals(mesh.metadata().mapElement())));
		}
		for (var way : List.of(passage, sunkenRoad, elevatedSubway)) {
			assertTrue(surfaceMeshes.stream().anyMatch(mesh -> way.equals(mesh.metadata().mapElement())));
		}
	}

	/** returns a test dataset representing a star-shaped junction of ways all meeting in a central shared node */
	private MapData createStarJunction(TagSet nodeTags, List<TagSet> wayTagSets) {
		var builder = new MapDataBuilder();
		MapNode centerNode = builder.createNode(0, 0, nodeTags);
		for (TagSet wayTags : wayTagSets) {
			var outerPos = VectorXZ.fromAngle(2 * PI * wayTagSets.indexOf(wayTags) / wayTagSets.size());
			MapNode outerNode = builder.createNode(outerPos.x, outerPos.z);
			builder.createWay(List.of(outerNode, centerNode), wayTags);
		}
		return builder.build();
	}

	@Test
	public void testGetSurfaceForNode() {

		MapData noPathData1 = createStarJunction(TagSet.of(), List.of(
				TagSet.of("highway", "residential", "surface", "concrete"),
				TagSet.of("highway", "residential", "surface", "asphalt"),
				TagSet.of("highway", "residential", "surface", "asphalt")));
		new RoadModule().applyTo(noPathData1);
		assertEquals(ASPHALT.defaultAppearance(),
				getSurfaceForNode(noPathData1.getMapNodes().stream().findAny().get()).get(new O2WConfig()));

		MapData noPathData = createStarJunction(TagSet.of(), List.of(
				TagSet.of("highway", "residential", "surface", "concrete"),
				TagSet.of("highway", "residential", "surface", "concrete"),
				TagSet.of("highway", "residential", "surface", "asphalt")));
		new RoadModule().applyTo(noPathData);
		assertEquals(CONCRETE.defaultAppearance(),
				getSurfaceForNode(noPathData.getMapNodes().stream().findAny().get()).get(new O2WConfig()));

		MapData mixedData = createStarJunction(TagSet.of(), List.of(
				TagSet.of("highway", "residential", "surface", "concrete"),
				TagSet.of("highway", "service", "surface", "asphalt"),
				TagSet.of("highway", "footway", "surface", "asphalt")));
		new RoadModule().applyTo(mixedData);
		assertEquals(CONCRETE.defaultAppearance(),
				getSurfaceForNode(mixedData.getMapNodes().stream().findAny().get()).get(new O2WConfig()));

		MapData allPathsData = createStarJunction(TagSet.of(), List.of(
				TagSet.of("highway", "path", "surface", "concrete"),
				TagSet.of("highway", "path", "surface", "asphalt"),
				TagSet.of("highway", "path", "surface", "asphalt")));
		new RoadModule().applyTo(allPathsData);
		assertEquals(ASPHALT.defaultAppearance(),
				getSurfaceForNode(allPathsData.getMapNodes().stream().findAny().get()).get(new O2WConfig()));

		MapData nodeTagData = createStarJunction(TagSet.of("surface", "gravel"), List.of(
				TagSet.of("highway", "residential", "surface", "concrete"),
				TagSet.of("highway", "residential", "surface", "asphalt"),
				TagSet.of("highway", "residential", "surface", "asphalt")));
		new RoadModule().applyTo(nodeTagData);
		assertEquals(GRAVEL.defaultAppearance(),
				getSurfaceForNode(nodeTagData.getMapNodes().stream().findAny().get()).get(new O2WConfig()));

	}

	@Test
	public void testFindMatchingLanes() {

		List<Lane> lanes1 = asList(
				new Lane(null, RoadModule.VEHICLE_LANE, RoadPart.LEFT, TagSet.of()),
				new Lane(null, RoadModule.KERB, RoadPart.LEFT, TagSet.of()),
				new Lane(null, RoadModule.SIDEWALK, RoadPart.LEFT, TagSet.of()));
		List<Lane> lanes2 = asList(
				new Lane(null, RoadModule.KERB, RoadPart.LEFT, TagSet.of()),
				new Lane(null, RoadModule.SIDEWALK, RoadPart.LEFT, TagSet.of()));

		Map<Integer, Integer> result = findMatchingLanes(lanes1, lanes2, true, false);

		assertEquals(2, result.size());
		assertEquals(0, (int)result.get(1));
		assertEquals(1, (int)result.get(2));

	}

	@Test
	public void testGetTagsWithPrefix() {

		TagSet tags = TagSet.of(
				"highway", "tertiary",
				"sidewalk", "both",
				"sidewalk:left:width", "2 m",
				"sidewalk:right:width", "3 m",
				"sidewalk:left:kerb", "lowered",
				"sidewalk:left:kerb:width", "0.30");

		TagSet sidewalkResult = RoadModule.Road.getTagsWithPrefix(tags, "sidewalk:left:", null);

		assertEquals(3, sidewalkResult.size());
		assertTrue(sidewalkResult.contains("width", "2 m"));
		assertTrue(sidewalkResult.contains("kerb", "lowered"));
		assertTrue(sidewalkResult.contains("kerb:width", "0.30"));

		TagSet kerbResult = RoadModule.Road.getTagsWithPrefix(tags, "sidewalk:left:kerb", "kerb");

		assertEquals(2, kerbResult.size());
		assertTrue(kerbResult.contains("kerb", "lowered"));
		assertTrue(kerbResult.contains("kerb:width", "0.30"));

	}

}
