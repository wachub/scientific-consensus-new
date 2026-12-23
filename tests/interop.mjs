// Independent reader for the fixed, validated fixtures (not a validator).
import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";
import assert from "node:assert/strict";

function encode(x) {
  if (typeof x === "string") return JSON.stringify(x);
  if (Array.isArray(x)) return "[" + x.map(encode).join(",") + "]";
  return "{" + Object.keys(x).sort().map(k => encode(k) + ":" + encode(x[k])).join(",") + "}";
}

const hash = bytes => createHash("sha256").update(bytes).digest("hex");
const read = path => JSON.parse(readFileSync("examples/" + path, "utf8"));
const route = read("routes/lab-a.json");
const report = read("reports/lab-c.json");
assert.equal(hash(encode(route)), report.route_id);
assert.equal(hash(encode(report)), "6aa81ff1cace4bbc6f9aa944434d414d7289cb33f2864eb84d707ff68490aac2");
assert.equal(hash(readFileSync("examples/reports/record.txt")), report.artifact_sha256);
assert.equal(route.starting_materials[0].quantity.value, "12.50");
console.log("Matched route, report and artifact digests.");
