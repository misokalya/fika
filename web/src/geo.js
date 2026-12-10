export function distanceMeters(longitudeA, latitudeA, longitudeB, latitudeB) {
  const radians = Math.PI / 180;
  const x = (longitudeB - longitudeA) * radians * Math.cos(((latitudeA + latitudeB) / 2) * radians);
  const y = (latitudeB - latitudeA) * radians;
  return Math.sqrt(x * x + y * y) * 6371000;
}

export function decodePolyline(encoded, precision = 6) {
  let index = 0;
  let latitude = 0;
  let longitude = 0;
  const factor = 10 ** precision;
  const points = [];
  while (index < encoded.length) {
    let result = 0;
    let shift = 0;
    let byte;
    do { byte = encoded.charCodeAt(index++) - 63; result |= (byte & 31) << shift; shift += 5; } while (byte >= 32);
    latitude += result & 1 ? ~(result >> 1) : result >> 1;
    result = 0;
    shift = 0;
    do { byte = encoded.charCodeAt(index++) - 63; result |= (byte & 31) << shift; shift += 5; } while (byte >= 32);
    longitude += result & 1 ? ~(result >> 1) : result >> 1;
    points.push([longitude / factor, latitude / factor]);
  }
  return points;
}

export function summarizeTrace(samples) {
  if (!samples.length) return { sample_count: 0, distance_m: 0, duration_seconds: 0, min_accuracy_m: null };
  let distance = 0;
  for (let index = 1; index < samples.length; index += 1) {
    distance += distanceMeters(samples[index - 1].longitude, samples[index - 1].latitude, samples[index].longitude, samples[index].latitude);
  }
  const duration = (Date.parse(samples[samples.length - 1].captured_at) - Date.parse(samples[0].captured_at)) / 1000;
  return { sample_count: samples.length, distance_m: Math.round(distance), duration_seconds: Math.max(0, Math.round(duration)), min_accuracy_m: Math.min(...samples.map((sample) => sample.accuracy_m)) };
}
