package org.osm2world.osm.creation;

import java.io.DataOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;

import org.osm2world.math.geo.LatLonBounds;
import org.osm2world.osm.data.OSMData;

import de.topobyte.osm4j.core.model.impl.Bounds;

/**
 * {@link OSMDataReader} fetching information from Overpass API.
 */
public record OverpassReader(String apiURL) implements OSMDataReader {

	public static final String DEFAULT_API_URL = "https://www.overpass-api.de/api/interpreter";

	/** accesses data from the default API at {@link #DEFAULT_API_URL} */
	public OverpassReader() {
		this(DEFAULT_API_URL);
	}

	@Override
	public OSMData getData(LatLonBounds bounds) throws IOException {
		var result = getData( "[out:json][timeout:45][bbox:"+bounds.minlat+","+bounds.minlon+","+bounds.maxlat+","+bounds.maxlon+"];"
				+ "(node;way;relation;)->.selected;"
				+ "(way.selected;rel.selected[type=building];rel.selected[type=multipolygon];)->.geometry;"
				+ "(.selected;.geometry >>;);out meta;");
		result.getData().setBounds(new Bounds(bounds.minlon, bounds.maxlon, bounds.maxlat, bounds.minlat));
		return new OSMData(result.getData());
	}

	/** fetches data according to an arbitrary query. */
	public OSMData getData(String queryString) throws IOException {

		HttpURLConnection connection = (HttpURLConnection) new URL(apiURL).openConnection();
		try {
			connection.setConnectTimeout(15_000);
			connection.setReadTimeout(65_000);
			connection.setDoInput(true);
			connection.setDoOutput(true);
			connection.setRequestProperty("Content-Type", "application/x-www-form-urlencoded");

			try (DataOutputStream printout = new DataOutputStream(connection.getOutputStream())) {

				printout.writeBytes("data=" + URLEncoder.encode(queryString, StandardCharsets.UTF_8));
				printout.flush();

			}

			try (InputStream inputStream = connection.getInputStream()) {

				String jsonResult = new String(inputStream.readAllBytes(), StandardCharsets.UTF_8);

				return new JsonStringReader(jsonResult).getAllData();

			}

		} catch (IOException e) {
			throw new IOException("Could not retrieve complete OSM data from " + apiURL, e);
		} finally {
			connection.disconnect();
		}

	}

}
