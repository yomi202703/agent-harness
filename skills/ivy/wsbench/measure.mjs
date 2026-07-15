// Drive the wsbench page headlessly and read the WS transport throughput.
// Chrome does not visibility-throttle WebSocket data, so headless is a valid
// measurement (unlike the WKWebView Channel test).
import { withPage } from "../../webcheck/lib/cdp.mjs";

const r = await withPage("http://localhost:8770/", async (p) => {
  await p.waitFor("window.__wsopen===true", { timeoutMs: 10000 });
  await p.eval("window.__startBench()");
  const res = await p.waitFor("window.__wsresult", { timeoutMs: 90000 });
  return { res, errs: p.errors() };
});
console.log("RESULT " + JSON.stringify(r.res));
if (r.errs && r.errs.length) console.log("ERRORS " + JSON.stringify(r.errs));
const mbps = r.res && r.res.mbps;
console.log(
  mbps >= 50 ? `GREEN transport ${mbps} MB/s (Channel was 1.74-4.66)`
  : mbps >= 20 ? `AMBER transport ${mbps} MB/s`
  : `RED transport ${mbps} MB/s`
);
