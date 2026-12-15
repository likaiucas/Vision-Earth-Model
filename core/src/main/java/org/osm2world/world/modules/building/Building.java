package org.osm2world.world.modules.building;

import static java.lang.Double.POSITIVE_INFINITY;
import static org.osm2world.map_elevation.data.GroundState.ON;
import static org.osm2world.math.algorithms.CAGUtil.subtractPolygons;
import static org.osm2world.math.algorithms.GeometryUtil.roughlyContains;
import static org.osm2world.util.FaultTolerantIterationUtil.forEach;
import static org.osm2world.util.ValueParseUtil.parseInt;
import static org.osm2world.util.ValueParseUtil.parseMeasure;
import static org.osm2world.util.ValueParseUtil.parseUInt;

import java.util.*;

import javax.annotation.Nullable;

import org.osm2world.conversion.O2WConfig;
import org.osm2world.map_data.data.*;
import org.osm2world.map_data.data.MapRelation.Membership;
import org.osm2world.map_data.data.overlaps.MapOverlap;
import org.osm2world.map_elevation.creation.EleConstraintEnforcer;
import org.osm2world.map_elevation.data.EleConnector;
import org.osm2world.map_elevation.data.EleConnectorGroup;
import org.osm2world.map_elevation.data.GroundState;
import org.osm2world.math.shapes.LineSegmentXZ;
import org.osm2world.math.shapes.PolygonShapeXZ;
import org.osm2world.math.shapes.SimplePolygonXZ;
import org.osm2world.scene.mesh.LevelOfDetail;
import org.osm2world.world.attachment.AttachmentSurface;
import org.osm2world.world.data.AreaWorldObject;
import org.osm2world.world.data.CachingProceduralWorldObject;
import org.osm2world.world.modules.building.indoor.IndoorWall;

/**
 * a building. Rendering a building is implemented as rendering all of its {@link BuildingPart}s.
 */
public class Building extends CachingProceduralWorldObject implements AreaWorldObject {

	/** a {@link MapArea} or {@link MapMultipolygonRelation} (for a multipolygon with multiple outer rings) */
	private final MapRelationElement element;

	private final O2WConfig config;

	private final List<BuildingPart> parts = new ArrayList<>();

	private final EleConnectorGroup outlineConnectors;

	private Map<NodeWithLevelAndHeights, List<LineSegmentXZ>> wallNodePolygonSegments = new HashMap<>();

	public Building(MapRelationElement element, O2WConfig config) {

		this.element = element;
		this.config = config;

		Optional<MapRelation> buildingRelation = element.getMemberships().stream()
				.filter(it -> "outline".equals(it.getRole()))
				.map(Membership::getRelation)
				.filter(it -> it.getTags().contains("type", "building"))
				.findAny();

		List<MapArea> areas = element instanceof MapMultipolygonRelation r
				? r.getAreas() : List.of((MapArea) element);

		Set<MapArea> partAreas = new LinkedHashSet<>();

		if (buildingRelation.isPresent()) {

			/* find building parts based on the relation */

			for (Membership membership : buildingRelation.get().getMembers()) {
				if ("part".equals(membership.getRole())) {
					if (membership.getElement() instanceof MapArea area) {
						partAreas.add(area);
					} else if (membership.getElement() instanceof MapMultipolygonRelation mpRelation) {
						partAreas.addAll(mpRelation.getAreas());
					}
				}
			}

		}

		/* supplement incomplete relations with unassigned parts within the outline */
		for (MapArea area : areas) {
			forEach(area.getOverlaps(), (MapOverlap<?, ?> overlap) -> {
				if (overlap.getOther(area) instanceof MapArea otherArea && !partAreas.contains(otherArea)) {
					String part = otherArea.getTags().getValue("building:part");
					if (part != null && !"no".equals(part)
							&& !hasBuildingPartMembership(otherArea)
							&& roughlyContains(area.getPolygon(), otherArea.getPolygon())
							&& !hasMoreSpecificOutline(otherArea, area)) {
						partAreas.add(otherArea);
					}
				}
			});
		}

		forEach(partAreas, area -> parts.add(BuildingPart.create(this, area, config)));

		/* use the building itself as a part if no parts exist, or in certain cases of non-standard mapping */

		boolean useBuildingAsPart = parts.isEmpty();

		String buildingPartValue = element.getTags().getValue("building:part");
		if (buildingPartValue != null && !"no".equals(buildingPartValue)) {
			// building is also tagged as a building part (non-standard mapping)
			useBuildingAsPart = true;
		}

		if (element instanceof MapArea area
				&& parts.stream().mapToDouble(p -> p.area.getPolygon().getArea()).sum() < 0.9 * area.getPolygon().getArea()) {
			var remainder = subtractPolygons(area.getPolygon(), parts.stream().map(p -> p.area.getPolygon()).toList());
			if (remainder.stream().mapToDouble(PolygonShapeXZ::getArea).sum() > 0.1 * area.getPolygon().getArea()) {
				// less than 90% of the building polygon is covered by building parts (non-standard mapping)
				useBuildingAsPart = true;
			}
		}

		var outlineTags = element.getTags();
		var aboveGroundLevels = parseUInt(outlineTags.getValue("building:levels"));
		var minimumHeight = parseMeasure(outlineTags.getValue("min_height"));
		var minimumLevel = parseUInt(outlineTags.getValue("building:min_level"));
		double lowestPartBase = parts.stream().mapToDouble(p -> p.levelStructure.bottomHeight()).min().orElse(0);
		if (aboveGroundLevels != null && aboveGroundLevels > 0 && lowestPartBase > 0
				&& (minimumHeight == null || minimumHeight <= 0) && (minimumLevel == null || minimumLevel == 0)
				&& parseInt(outlineTags.getValue("layer"), 0) == 0
				&& ON == getGroundState() && !outlineTags.contains("building", "roof")) {
			// The outline describes occupied floors, but the parts only describe
			// elevated volumes. Reconstruct the missing base up to the first part.
			var baseTags = TagSet.of("building:levels", aboveGroundLevels.toString(),
					"min_height", "0", "building:min_level", "0", "height", Double.toString(lowestPartBase),
					"roof:shape", "flat", "roof:height", "0", "roof:levels", "0", "roof:lines", "no");
			forEach(areas, area -> parts.add(new BuildingPart(this, area, config, baseTags)));
		} else if (useBuildingAsPart) {
			areas.forEach(area -> parts.add(BuildingPart.create(this, area, config)));
		}

		/* create connectors along the outline.
		 * Because the ground around buildings is not necessarily plane,
		 * they aren't directly used for ele, but instead their minimum.
		 */

		outlineConnectors = new EleConnectorGroup();
		areas.forEach(area -> outlineConnectors.addConnectorsFor(area.getPolygon(), null, ON));

	}

	private static boolean hasBuildingPartMembership(MapRelationElement element) {
		return element.getMemberships().stream().anyMatch(membership ->
				("part".equals(membership.getRole()) && membership.getRelation().getTags().contains("type", "building"))
				|| (element instanceof MapArea && membership.getRelation() instanceof MapMultipolygonRelation relation
						&& hasBuildingPartMembership(relation)));
	}

	private static boolean hasMoreSpecificOutline(MapArea part, MapArea currentOutline) {
		double currentSize = currentOutline.getPolygon().getArea();
		for (var overlap : part.getOverlaps()) {
			if (overlap.getOther(part) instanceof MapArea candidate && candidate != currentOutline) {
				String building = candidate.getTags().getValue("building");
				if (building == null || "no".equals(building)
						|| candidate.getTags().containsKey("building:part")) continue;
				double size = candidate.getPolygon().getArea();
				if ((size < currentSize || (size == currentSize && candidate.getId() < currentOutline.getId()))
						&& roughlyContains(candidate.getPolygon(), part.getPolygon())) {
					return true;
				}
			}
		}
		return false;
	}

	public List<BuildingPart> getParts() {
		return parts;
	}

	@Override
	public MapArea getPrimaryMapElement() {
		if (element instanceof MapArea a) {
			return a;
		} else if (element instanceof MapMultipolygonRelation r) {
			return r.getAreas().get(0);
		} else {
			throw new Error("unexpected element type: " + element.getClass().getSimpleName());
		}
	}

	@Override
	public String toString() {
		return "Building(" + element + ")";
	}

	@Override
	public GroundState getGroundState() {
		if (element.getTags().contains("location", "underground")
				|| element.getTags().contains("location", "underwater")) {
			return GroundState.BELOW;
		}
		return GroundState.ON;
	}

	@Override
	public EleConnectorGroup getEleConnectors() {
		return outlineConnectors;
	}

	@Override
	public void defineEleConstraints(EleConstraintEnforcer enforcer) { }

	@Override
	public SimplePolygonXZ getOutlinePolygonXZ() {
		if (element instanceof MapArea area) {
			return area.getPolygon().getOuter().makeCounterclockwise();
		} else if (element instanceof MapMultipolygonRelation r) {
			var largestPolygon = r.getAreas().stream().map(MapArea::getPolygon).max(Comparator.comparingDouble(PolygonShapeXZ::getArea));
			assert largestPolygon.isPresent();
			return largestPolygon.get().getOuter().makeCounterclockwise();
		} else {
			throw new Error("unexpected element type: " + element.getClass().getSimpleName());
		}
	}

	public double getGroundLevelEle() {

		double minEle = POSITIVE_INFINITY;

		for (EleConnector c : outlineConnectors) {
			if (c.getPosXYZ().y < minEle) {
				minEle = c.getPosXYZ().y;
			}
		}

		return minEle;

	}

	@Override
	protected @Nullable LevelOfDetail getConfiguredLod() {
		return config.lod();
	}

	/** Decides whether to export level metadata for this building */
	protected boolean exportLevelMetadata() {
		return switch (config.exportLevels()) {
			case "true" -> true;
			case "indoor" -> this.getParts().stream().anyMatch(BuildingPart::hasIndoorFeatures);
			default -> false;
		};
	}

	/**
	 * Sets level metadata to the target if {@link #exportLevelMetadata()} is true.
	 *
	 * @param levels  list of {@link LevelAndHeightData.Level} objects or Integer values
	 */
	public void setLevelMetadataToTarget(Target target, List<?> levels) {
		if (exportLevelMetadata()) {
			List<String> levelValues = levels.stream()
					.filter(l -> l instanceof LevelAndHeightData.Level || l instanceof Integer)
					.mapToInt(l -> l instanceof LevelAndHeightData.Level level ? level.level : (int) l)
					.mapToObj(Integer::toString)
					.toList();
			target.setCurrentMetadata(Map.of("level", String.join(";", levelValues)));
		}
	}

	@Override
	public void buildMeshesAndModels(Target target) {
		forEach(parts, part -> part.buildMeshesAndModels(target));
		IndoorWall.renderNodePolygons(target, wallNodePolygonSegments, config);
	}

	@Override
	public Collection<AttachmentSurface> getAttachmentSurfaces() {
		List<AttachmentSurface> result = new ArrayList<>(super.getAttachmentSurfaces());
		forEach(parts, part -> result.addAll(part.getAttachmentSurfaces()));
		return result;
	}

	@Override
	public Collection<PolygonShapeXZ> getRawGroundFootprint() {
		return List.of(); // BuildingParts return their own footprint if necessary
	}

	public record NodeWithLevelAndHeights(
			MapNode node, Integer level, double heightAboveGround, double ceilingHeightAboveGround, double roofHeightAboveGround
	) {}

	public void addLineSegmentToPolygonMap(MapNode node, Integer level, LineSegmentXZ line,
			double heightAboveGround, double ceilingHeightAboveGround, double roofHeightAboveGround) {
		var newNode = new NodeWithLevelAndHeights(node, level, heightAboveGround, ceilingHeightAboveGround, roofHeightAboveGround);
		if (wallNodePolygonSegments.get(newNode) != null) {
			wallNodePolygonSegments.get(newNode).add(line);
		} else {
			wallNodePolygonSegments.put(newNode, new ArrayList<>(List.of(line)));
		}
	}

}
