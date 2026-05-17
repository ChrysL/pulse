// Decode Google's Encoded Polyline Algorithm Format
// Strava uses this format for storing GPS coordinates efficiently
// Based on: https://developers.google.com/maps/documentation/utilities/polylinealgorithm

export function decodePolyline(encoded: string | undefined | null): [number, number][] {
    if (!encoded) return [];

    const coordinates: [number, number][] = [];
    let index = 0;
    let lat = 0;
    let lng = 0;

    while (index < encoded.length) {
        let shift = 0;
        let result = 0;
        let byte: number;

        // Decode latitude
        do {
            byte = encoded.charCodeAt(index++) - 63;
            result |= (byte & 0x1f) << shift;
            shift += 5;
        } while (byte >= 0x20);

        const deltaLat = (result & 1) ? ~(result >> 1) : (result >> 1);
        lat += deltaLat;

        shift = 0;
        result = 0;

        // Decode longitude
        do {
            byte = encoded.charCodeAt(index++) - 63;
            result |= (byte & 0x1f) << shift;
            shift += 5;
        } while (byte >= 0x20);

        const deltaLng = (result & 1) ? ~(result >> 1) : (result >> 1);
        lng += deltaLng;

        coordinates.push([lat / 1e5, lng / 1e5]);
    }

    return coordinates;
}

// Helper to calculate the bounding box of coordinates
export function getBounds(coordinates: [number, number][]): [[number, number], [number, number]] | null {
    if (coordinates.length === 0) return null;

    let minLat = Infinity;
    let maxLat = -Infinity;
    let minLng = Infinity;
    let maxLng = -Infinity;

    for (const [lat, lng] of coordinates) {
        minLat = Math.min(minLat, lat);
        maxLat = Math.max(maxLat, lat);
        minLng = Math.min(minLng, lng);
        maxLng = Math.max(maxLng, lng);
    }

    return [[minLat, minLng], [maxLat, maxLng]];
}

// Helper to get the center point of coordinates
export function getCenter(coordinates: [number, number][]): [number, number] | null {
    const bounds = getBounds(coordinates);
    if (!bounds) return null;

    const [[minLat, minLng], [maxLat, maxLng]] = bounds;
    return [(minLat + maxLat) / 2, (minLng + maxLng) / 2];
}
