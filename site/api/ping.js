// The daily "is there a newer version?" check. Answers with the latest version and counts the caller as one
// anonymous user: a salted hash of the IP goes into HyperLogLog sets (about 1% error), never the IP itself.
// Needs UPSTASH_REDIS_REST_URL, UPSTASH_REDIS_REST_TOKEN and PING_SALT; without them it still answers, it just does not count.
import { createHash } from "node:crypto";
import latest from "../public/latest.json" with { type: "json" };

export default async function handler(req, res) {
  res.setHeader("Cache-Control", "no-store");
  const { UPSTASH_REDIS_REST_URL: url, UPSTASH_REDIS_REST_TOKEN: token, PING_SALT: salt } = process.env;
  if (url && token && salt) await count(req, url, token, salt);   // before answering: a serverless function is frozen once it has answered
  res.status(200).json({ version: latest.version });
}

async function count(req, url, token, salt) {
  try {
    const ip = String(req.headers["x-forwarded-for"] || "").split(",")[0].trim() || "unknown";
    const id = createHash("sha256").update(salt + ip).digest("hex").slice(0, 16);
    const day = new Date().toISOString().slice(0, 10);
    const ver = (/^shellm\/([\d.]+(?:b\d+)?)$/.exec(req.headers["user-agent"] || "") || [])[1] || "other";
    await fetch(`${url}/pipeline`, {
      method: "POST",
      headers: { Authorization: `Bearer ${token}` },
      signal: AbortSignal.timeout(1500),
      body: JSON.stringify([
        ["PFADD", `d:${day}`, id], ["EXPIRE", `d:${day}`, 60 * 86400],
        ["PFADD", "all", id], ["PFADD", `v:${ver}`, id],
      ]),
    });
  } catch { /* counting must never break the update check */ }
}
