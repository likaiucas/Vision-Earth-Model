package org.osm2world.world.modules.building;

import static org.junit.Assert.*;
import static org.osm2world.util.test.TestFileUtil.getTestFile;

import java.io.File;
import java.io.IOException;
import java.util.ArrayList;
import java.util.Collection;
import java.util.List;
import java.util.Map;
import java.util.stream.Stream;

import org.junit.Test;
import org.osm2world.O2WConverter;
import org.osm2world.map_data.creation.MapDataBuilder;
import org.osm2world.map_data.data.MapArea;
import org.osm2world.map_data.data.MapData;
import org.osm2world.map_data.data.MapNode;
import org.osm2world.map_data.data.TagSet;
import org.osm2world.osm.creation.OSMFileReader;
import org.osm2world.scene.Scene;
import org.osm2world.scene.material.DefaultMaterials;
import org.osm2world.util.test.TestFileUtil;

import com.google.common.collect.Lists;

public class BuildingModuleTest {

	@Test
	public void testCanopySupportsPreserveElevatedRoofClearance() throws IOException {
		var builder = new MapDataBuilder();
		var groundRoof = builder.createWayArea(List.of(builder.createNode(0, 0), builder.createNode(10, 0),
				builder.createNode(10, 2), builder.createNode(0, 2)), TagSet.of("building", "roof"));
		var elevatedRoof = builder.createWayArea(List.of(builder.createNode(20, 0), builder.createNode(30, 0),
				builder.createNode(30, 2), builder.createNode(20, 2)), TagSet.of("building", "roof", "layer", "1"));
		var slopingRoof = builder.createWayArea(List.of(builder.createNode(40, 0), builder.createNode(50, 0),
				builder.createNode(50, 2), builder.createNode(40, 2)), TagSet.of("building", "roof"));
		new O2WConverter().convert(builder.build(), null);

		var canopy = ((RoofBuildingPart) groundRoof.getPrimaryRepresentation()).getBuilding();
		var elevated = ((RoofBuildingPart) elevatedRoof.getPrimaryRepresentation()).getBuilding();
		assertEquals(canopy.getGroundLevelEle(), lowestMeshVertex(canopy), 1e-6);
		assertTrue(lowestMeshVertex(elevated) > elevated.getGroundLevelEle() + 1);

		var slopingCanopy = (RoofBuildingPart) slopingRoof.getPrimaryRepresentation();
		var raisedFooting = slopingCanopy.getEleConnectors().iterator().next();
		for (var footing : slopingCanopy.getEleConnectors()) {
			assertEquals(0, footing.getPosXYZ().y, 1e-6); // initialized by the elevation phase
			footing.setPosXYZ(footing.pos.xyz(footing == raisedFooting ? 0.7 : 0.4));
		}
		assertEquals(0.4, lowestMeshVertex(slopingCanopy.getBuilding()), 1e-6);
	}

	private static double lowestMeshVertex(Building building) {
		return building.buildMeshes().stream().flatMap(mesh -> mesh.asMesh().geometry.asTriangles().triangles.stream())
				.flatMap(triangle -> Stream.of(triangle.v1, triangle.v2, triangle.v3))
				.mapToDouble(vertex -> vertex.y).min().orElseThrow();
	}

	@Test
	public void testRoofWithoutWalls() throws IOException {

		File testFile = getTestFile("issue-203.osm");

		Scene results = new O2WConverter().convert(new OSMFileReader(testFile), null, null);

		Collection<MapArea> areas = results.getMapData().getMapAreas();
		assertEquals(5, areas.size());

		MapArea buildingArea = areas.stream().filter(a -> a.getId() == 103224).findFirst().get();
		assertTrue(buildingArea.getPrimaryRepresentation() instanceof Building);
		Building building = (Building) buildingArea.getPrimaryRepresentation();
		assertEquals(4, building.getParts().size());

		for (BuildingPart part : building.getParts()) {
			part.buildMeshes();
		}

	}

	@Test
	public void testBuildingWithOverhang() throws IOException {

		var builder = new MapDataBuilder();

		List<MapNode> nodes = List.of(
				builder.createNode(0, 0),
				builder.createNode(10, 0),
				builder.createNode(15, 0),
				builder.createNode(15, 10),
				builder.createNode(10, 10),
				builder.createNode(0, 10)
		);

		MapArea buildingArea = builder.createWayArea(
				List.of(nodes.get(0), nodes.get(1), nodes.get(4), nodes.get(5)),
				TagSet.of("building", "yes"));

		MapArea partBottom = builder.createWayArea(
				buildingArea.getBoundaryNodes(),
				TagSet.of("building:part", "yes", "building:levels", "1"));
		MapArea partTop = builder.createWayArea(
				List.of(nodes.get(0), nodes.get(2), nodes.get(3), nodes.get(4)),
				TagSet.of("building:part", "yes", "building:levels", "2", "building:min_level", "1"));

		builder.createRelation(List.of(
				Map.entry("outline", buildingArea),
				Map.entry("part", partBottom),
				Map.entry("part", partTop)
		), TagSet.of("type", "building"));

		MapData mapData = builder.build();
		new O2WConverter().convert(mapData, null);

		if (!(buildingArea.getPrimaryRepresentation() instanceof Building building)) {
			fail();
		} else {
			assertEquals(2, building.getParts().size());
		}

	}

	@Test
	public void testBuildingWithPartOutsideOutline() throws IOException {

		var builder = new MapDataBuilder();

		List<MapNode> nodes = List.of(
				builder.createNode(0, 0),
				builder.createNode(10, 0),
				builder.createNode(15, 0),
				builder.createNode(20, 0),
				builder.createNode(20, 10),
				builder.createNode(15, 10),
				builder.createNode(10, 10),
				builder.createNode(0, 10)
		);

		MapArea buildingArea = builder.createWayArea(
				List.of(nodes.get(0), nodes.get(1), nodes.get(6), nodes.get(7)),
				TagSet.of("building", "yes"));

		MapArea partBottom = builder.createWayArea(
				buildingArea.getBoundaryNodes(),
				TagSet.of("building:part", "yes", "building:levels", "1"));
		MapArea partTop1 = builder.createWayArea(
				List.of(nodes.get(0), nodes.get(2), nodes.get(5), nodes.get(7)),
				TagSet.of("building:part", "yes", "building:levels", "2", "building:min_level", "1"));
		MapArea partTop2 = builder.createWayArea(
				List.of(nodes.get(2), nodes.get(3), nodes.get(4), nodes.get(5)),
				TagSet.of("building:part", "yes", "building:levels", "2", "building:min_level", "1"));

		builder.createRelation(List.of(
				Map.entry("outline", buildingArea),
				Map.entry("part", partBottom),
				Map.entry("part", partTop1),
				Map.entry("part", partTop2)
		), TagSet.of("type", "building"));

		MapData mapData = builder.build();
		new O2WConverter().convert(mapData, null);

		if (!(buildingArea.getPrimaryRepresentation() instanceof Building building)) {
			fail();
		} else {
			assertEquals(3, building.getParts().size());
		}

	}

	@Test
	public void testIncompleteBuildingRelation() {

		var builder = new MapDataBuilder();
		var outline = List.of(builder.createNode(0, 0), builder.createNode(20, 0),
				builder.createNode(20, 20), builder.createNode(0, 20));
		var buildingArea = builder.createWayArea(outline, TagSet.of("building", "yes"));
		var plinth = builder.createWayArea(outline, TagSet.of("building:part", "yes", "height", "20"));
		var towerFootprint = List.of(builder.createNode(2, 2), builder.createNode(8, 2),
				builder.createNode(8, 8), builder.createNode(2, 8));
		var shaft = builder.createWayArea(towerFootprint,
				TagSet.of("building:part", "yes", "min_height", "20", "height", "70"));
		var spire = builder.createWayArea(towerFootprint,
				TagSet.of("building:part", "yes", "min_height", "70", "height", "120"));
		var assignedElsewhere = builder.createWayArea(towerFootprint, TagSet.of("building:part", "yes"));

		builder.createRelation(List.of(Map.entry("outline", buildingArea), Map.entry("part", plinth),
				Map.entry("part", spire), Map.entry("part", spire)), TagSet.of("type", "building"));
		builder.createRelation(List.of(Map.entry("part", assignedElsewhere)), TagSet.of("type", "building"));

		new O2WConverter().convert(builder.build(), null);

		var building = (Building) buildingArea.getPrimaryRepresentation();
		assertEquals(List.of(plinth, spire, shaft), building.getParts().stream().map(part -> part.area).toList());

	}

	@Test
	public void testUnassignedPartBelongsToSmallerOutline() {
		var builder = new MapDataBuilder();
		var outer = builder.createWayArea(List.of(builder.createNode(0, 0), builder.createNode(20, 0),
				builder.createNode(20, 20), builder.createNode(0, 20)), TagSet.of("building", "yes"));
		var inner = builder.createWayArea(List.of(builder.createNode(2, 2), builder.createNode(10, 2),
				builder.createNode(10, 10), builder.createNode(2, 10)), TagSet.of("building", "yes"));
		var part = builder.createWayArea(List.of(builder.createNode(3, 3), builder.createNode(8, 3),
				builder.createNode(8, 8), builder.createNode(3, 8)), TagSet.of("building:part", "yes"));
		new O2WConverter().convert(builder.build(), null);
		var outerBuilding = outer.getRepresentations().stream().filter(Building.class::isInstance)
				.map(Building.class::cast).findFirst().orElseThrow();
		var innerBuilding = inner.getRepresentations().stream().filter(Building.class::isInstance)
				.map(Building.class::cast).findFirst().orElseThrow();
		assertTrue(outerBuilding.getParts().stream().noneMatch(p -> p.area == part));
		assertTrue(innerBuilding.getParts().stream().anyMatch(p -> p.area == part));
	}

	@Test
	public void testElevatedRoofPartsWithMappedOccupiedFloors() {
		assertBaseUnderElevatedPart("roof", false);
	}

	@Test
	public void testElevatedSolidPartsWithMappedOccupiedFloors() {
		assertBaseUnderElevatedPart("yes", false);
	}

	@Test
	public void testExplicitlyElevatedBuildingKeepsClearance() {
		assertBaseUnderElevatedPart("yes", true);
	}

	private static void assertBaseUnderElevatedPart(String partType, boolean elevatedOutline) {
		var builder = new MapDataBuilder();
		var outline = List.of(builder.createNode(0, 0), builder.createNode(20, 0),
				builder.createNode(20, 20), builder.createNode(0, 20));
		var buildingArea = builder.createWayArea(outline,
				TagSet.of("building", "civic", "building:levels", "3", "min_height", elevatedOutline ? "6" : "0"));
		var elevatedPart = builder.createWayArea(outline, TagSet.of("building:part", partType,
				"min_height", "6", "height", "8", "roof:shape", "flat"));
		builder.createRelation(List.of(Map.entry("outline", buildingArea), Map.entry("part", elevatedPart)),
				TagSet.of("type", "building"));

		new O2WConverter().convert(builder.build(), null);
		var building = buildingArea.getRepresentations().stream().filter(Building.class::isInstance)
				.map(Building.class::cast).findFirst().orElseThrow();
		if (elevatedOutline) {
			assertEquals(1, building.getParts().size());
			assertEquals(6, building.getParts().get(0).levelStructure.bottomHeight(), 1e-8);
			return;
		}
		assertEquals(2, building.getParts().size());
		var base = building.getParts().stream().filter(p -> p.getPrimaryMapElement() == buildingArea)
				.findFirst().orElseThrow();
		assertEquals(0, base.levelStructure.bottomHeight(), 1e-8);
		assertEquals(6, base.levelStructure.height(), 1e-8);
	}

	@Test
	public void testMultipleOuters() throws IOException {

		File testFile = TestFileUtil.getTestFile("mp_two_outer_roof.osm");

		O2WConverter o2w = new O2WConverter();
		Scene scene = o2w.convert(new OSMFileReader(testFile), null, null);

		ArrayList<Building> buildings = Lists.newArrayList(scene.getWorldObjects(Building.class));

		assertSame(1, buildings.size());

		assertTrue(buildings.get(0).buildMeshes().stream().anyMatch(it ->
				DefaultMaterials.ROOF_DEFAULT.defaultAppearance().equals(it.asMesh().material)));

		assertFalse(scene.getMeshes().isEmpty());

	}

}
