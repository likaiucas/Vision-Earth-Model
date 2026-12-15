package org.osm2world.world.modules.building;

import static java.util.Comparator.comparingDouble;
import static org.osm2world.map_elevation.data.GroundState.ON;
import static org.osm2world.scene.material.DefaultMaterials.GLASS_WALL;
import static org.osm2world.scene.material.DefaultMaterials.STEEL;
import static org.osm2world.util.ValueParseUtil.parseInt;

import java.util.ArrayList;
import java.util.List;

import org.osm2world.conversion.O2WConfig;
import org.osm2world.map_data.data.MapArea;
import org.osm2world.map_data.data.TagSet;
import org.osm2world.map_elevation.data.EleConnector;
import org.osm2world.math.shapes.LineSegmentXZ;
import org.osm2world.scene.material.Material;
import org.osm2world.scene.material.MaterialOrRef;

/**
 * a special kind of building part representing a roof without walls
 */
public class RoofBuildingPart extends BuildingPart {

	private final List<EleConnector> supportFootings;

	public RoofBuildingPart(Building building, MapArea area, O2WConfig config) {
		super(building, area, config);
		supportFootings = createSupportFootings();
	}

	@Override
	public Iterable<EleConnector> getEleConnectors() {
		return supportFootings;
	}

	private List<EleConnector> createSupportFootings() {
		// A standalone canopy needs supports. Roof parts and explicitly elevated roofs may
		// have a supporting structure elsewhere, so leave their ground clearance intact.
		if (area != building.getPrimaryMapElement() || !tags.contains("building", "roof")
				|| parseInt(tags.getValue("layer"), 0) != 0
				|| parseInt(tags.getValue("building:min_level"), 0) != 0
				|| tags.containsKey("min_height") || tags.containsKey("level")
				|| building.getGroundState() != ON || levelStructure.bottomHeight() <= 0.2) {
			return List.of();
		}

		var footprint = getPolygon();
		var rectangle = footprint.getOuter().minimumRotatedBoundingBox();
		var axis = rectangle.getSegments().stream().max(comparingDouble(LineSegmentXZ::getLength)).orElseThrow();
		var center = rectangle.getCentroid();
		double length = axis.getLength();
		int columns = Math.max(1, (int) Math.ceil(length / 6));
		var footings = new ArrayList<EleConnector>(columns);
		for (int i = 0; i < columns; i++) {
			double offset = length * ((i + 0.5) / columns - 0.5);
			var point = center.add(axis.getDirection().mult(offset));
			if (!footprint.contains(point)) continue;
			boolean insideBuilding = area.getOverlaps().stream().anyMatch(overlap ->
					overlap.getOther(area) instanceof MapArea other
					&& other.getTags().containsKey("building")
					&& !other.getTags().contains("building", "roof")
					&& !other.getTags().contains("building", "no")
					&& other.getPolygon().contains(point));
			if (!insideBuilding) footings.add(new EleConnector(point, null, ON));
		}
		return List.copyOf(footings);
	}

	@Override
	public void buildMeshesAndModels(Target target) {
		super.buildMeshesAndModels(target);
		if (supportFootings.isEmpty()) return;

		boolean transparent = isTransparent();
		double datum = building.getGroundLevelEle();
		target.setCurrentLodRange(null);
		for (var footing : supportFootings) {
			var base = footing.getPosXYZ();
			double roofBottom = transparent ? levelStructure.heightWithoutRoof() + roof.getRoofHeightAt(footing.pos)
					: levelStructure.bottomHeight();
			double height = datum + roofBottom - base.y;
			if (height > 0.001) {
				target.drawColumn(STEEL.get(config), 4, base, height, 0.09, 0.09, true, true);
			}
		}
	}

	/** whether this roof is at least partially transparent */
	private boolean isTransparent() {
		return config.mapStyle().getTransparentVariant(super.createWallMaterial(tags, config)) != null
				|| config.mapStyle().getTransparentVariant(super.createRoofMaterial(tags, config)) != null;
	}

	@Override
	protected boolean isBottomless() {
		return isTransparent();
	}

	@Override
	protected Material createWallMaterial(TagSet tags, O2WConfig config) {

		Material result = super.createWallMaterial(tags, config);

		if (!tags.containsKey("building:material") && tags.containsKey("roof:material")) {
			// use a roof-dependent default material for the small bit of "wall" below the roof
			if ("glass".equals(tags.getValue("roof:material"))) {
				result = GLASS_WALL.get(config);
			}
		}

		return modifyIfTransparent(result);

	}

	@Override
	protected Material createRoofMaterial(TagSet tags, O2WConfig config) {
		return modifyIfTransparent(super.createRoofMaterial(tags, config));
	}

	private Material modifyIfTransparent(MaterialOrRef material) {

		if (isTransparent()) {

			Material result = config.mapStyle().getTransparentVariant(material);
			if (result == null) {
				result = material.get(config);
			}

			return result.makeDoubleSided();

		} else {
			return material.get(config);
		}

	}

}
