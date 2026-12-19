// Your numbers: /api/stats?key=STATS_KEY  ->  {"dau": today, "wau": last 7 days, "mau": last 30 days, "total": ever, "versions": {...}}
// "Users" are distinct networks (one office behind one address counts once; one person on two networks counts twice).
export default async function handler(req, res) {
  res.setHeader("Cache-Control", "no-store");
  const { UPSTASH_REDIS_REST_URL: url, UPSTASH_REDIS_REST_TOKEN: token, STATS_KEY: key } = process.env;
  if (!key || req.query.key !== key) return res.status(401).json({ error: "no" });
  const days = n => Array.from({ length: n }, (_, i) => `d:${new Date(Date.now() - i * 864e5).toISOString().slice(0, 10)}`);
  const run = async cmds => (await (await fetch(`${url}/pipeline`, { method: "POST", headers: { Authorization: `Bearer ${token}` }, body: JSON.stringify(cmds) })).json()).map(r => r.result);
  const [dau, wau, mau, total, versions] = await run([["PFCOUNT", ...days(1)], ["PFCOUNT", ...days(7)], ["PFCOUNT", ...days(30)], ["PFCOUNT", "all"], ["KEYS", "v:*"]]);
  const counts = versions.length ? await run(versions.map(k => ["PFCOUNT", k])) : [];
  res.status(200).json({ dau, wau, mau, total, versions: Object.fromEntries(versions.map((k, i) => [k.slice(2), counts[i]])) });
}
