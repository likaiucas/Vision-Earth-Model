package org.osm2world.math.algorithms;

import static org.osm2world.math.algorithms.FaceDecompositionUtil.splitPolygonIntoFaces;
import static org.osm2world.math.algorithms.JTSConversionUtil.polygonsFromJTS;
import static org.osm2world.math.algorithms.JTSConversionUtil.toJTS;

import java.util.Collection;
import java.util.List;
import java.util.NoSuchElementException;

import org.locationtech.jts.geom.Geometry;
import org.locationtech.jts.geom.Polygon;
import org.locationtech.jts.geom.util.GeometryFixer;
import org.locationtech.jts.operation.overlayng.OverlayNG;
import org.locationtech.jts.operation.overlayng.OverlayNGRobust;
import org.osm2world.math.shapes.PolygonShapeXZ;
import org.osm2world.math.shapes.PolygonWithHolesXZ;
import org.osm2world.math.shapes.SimplePolygonXZ;
import org.osm2world.util.exception.InvalidGeometryException;

/**
 * utility class for Constructive Area Geometry (CAG),
 * boolean operations on areas
 */
public final class CAGUtil {

	private CAGUtil() {
	}

	/**
	 * takes a polygon outline, "subtracts" a collection of other polygons (which may themselves have holes),
	 * and returns a collection of polygons that covers the difference area.
	 * <p>
	 * The result polygons should cover the area that was within the original polygon,
	 * but not within a subtracted polygon.
	 *
	 * @return polygons without self-intersections, but maybe with holes
	 */
	public static final Collection<PolygonWithHolesXZ> subtractPolygons(
			PolygonShapeXZ basePolygon, List<? extends PolygonShapeXZ> subtractPolygons) {
		try {
			return splitPolygonIntoFaces(basePolygon, subtractPolygons, List.of());
		} catch (NoSuchElementException | InvalidGeometryException error) {
			return subtractPolygonsWithJTS(basePolygon, subtractPolygons);
		}
	}

	private static final Collection<PolygonWithHolesXZ> subtractPolygonsWithJTS(
			PolygonShapeXZ basePolygon, List<? extends PolygonShapeXZ> subtractPolygons) {
		var base = validGeometry(basePolygon);
		var cutouts = subtractPolygons.stream().map(CAGUtil::validGeometry).toList();
		if (cutouts.isEmpty()) return polygonsFromJTS(base);
		var union = OverlayNGRobust.union(cutouts);
		return polygonsFromJTS(OverlayNGRobust.overlay(base, union, OverlayNG.DIFFERENCE));
	}

	private static Geometry validGeometry(PolygonShapeXZ polygon) {
		var geometry = toJTS(polygon);
		return geometry.isValid() ? geometry : GeometryFixer.fix(geometry);
	}
	/**
	 * calculates the intersection area of a collection of polygons.
	 *
	 * The result polygons should cover the area that was
	 * within all of the polygons.
	 */
	public static final Collection<PolygonWithHolesXZ> intersectPolygons(
			List<? extends SimplePolygonXZ> intersectPolygons) {

		if (intersectPolygons.isEmpty()) { throw new IllegalArgumentException(); }

		Geometry remainingGeometry = null;

		for (SimplePolygonXZ poly : intersectPolygons) {

			Polygon jtsPoly = toJTS(poly);

			if (remainingGeometry == null) {
				remainingGeometry = jtsPoly;
			} else {
				remainingGeometry = remainingGeometry.intersection(jtsPoly);
			}

		}

		return polygonsFromJTS(remainingGeometry);

	}

}
