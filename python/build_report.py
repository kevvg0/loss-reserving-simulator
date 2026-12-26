"""Build the one-page report.pdf from results/:  uv run python python/build_report.py"""
from __future__ import annotations

import base64
import json
import subprocess
import sys

from reserving.simulator import ROOT


def main() -> int:
    s = json.loads((ROOT / "results" / "summary.json").read_text())
    b, sim = s["backtest"], {r["scenario"]: r for r in s["simulation"]}
    a, st, sp, sl, inf = b["All"], sim["stable"], sim["speed_up"], sim["slow_down"], sim["inflation"]
    img = base64.b64encode((ROOT / "figures" / "coverage_compact.png").read_bytes()).decode()

    def p(x):
        return f"{abs(x):.0%}"

    html = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>How far can you trust a loss reserve?</title>
<style>
@page {{ size: Letter; margin: 0.5in 0.6in; }}
body {{ font-family: "Helvetica Neue", Arial, sans-serif; color: #191919; font-size: 10pt; line-height: 1.36; }}
h1 {{ font-size: 17pt; margin: 0 0 2px; }} .sub {{ color: #666; font-size: 9pt; margin-bottom: 10px; }}
h2 {{ font-size: 10.5pt; text-transform: uppercase; letter-spacing: .04em; color: #257de0; margin: 10px 0 2px; }}
p {{ margin: 0 0 5px; }} ul {{ margin: 2px 0 0 0; padding-left: 16px; }} li {{ margin-bottom: 3px; }}
.big {{ font-size: 12pt; }} img {{ width: 84%; display: block; margin: 4px auto 0; }}
.cap {{ color: #666; font-size: 8pt; text-align: center; margin-bottom: 5px; }}
</style></head><body>
<h1>How far can you trust a loss reserve?</h1>
<div class="sub">Actuarial portfolio project · Python and R · Data: CAS Schedule P loss triangles, accident years 1998 to 2007</div>

<h2>The question</h2>
<p>Insurers must set money aside today for claims that will be paid over many years. When an actuary says "we are 90% sure
the cost will land in this range", how often is that true?</p>

<h2>The method</h2>
<p>I built the standard methods in both Python and R: the chain ladder, which projects old payment patterns onto newer claims, and
two ways to put a range around it (Mack's formula and a bootstrap). I tested the ranges two ways. First, on 10,000 made-up
insurers where I know the true answer. Second, on {a['n']:.0f} loss histories from real US insurers: I set each reserve using only what was known at the
end of 2007, then compared it with what was actually paid by 2016.</p>

<h2>The finding</h2>
<p class="big"><b>For real insurers, the "90%" range held the actual cost only {p(a['mack_inside'])} of the time.</b></p>
<img src="data:image/png;base64,{img}">
<div class="cap">How often the actual cost fell inside Mack's 90% range. Blue: simulated insurers, 2,000 per row. Orange: real ones.</div>
<ul>
<li><b>In total, the method was close.</b> Added together, the real reserves were within {p(a['total_reserve_vs_actual'])} of what was paid.
The problem is single companies: the typical reserve missed by {p(a['cl_median_abs_error'])}.</li>
<li><b>Even in a perfect world the range is too narrow:</b> {p(st['mack_inside'])} when nothing changes.</li>
<li><b>Change is what breaks it.</b> If claims have been paid 15% faster for three years, the reserve comes out {p(sp['total_reserve_vs_actual'])} too
high on average; 15% slower, {p(sl['total_reserve_vs_actual'])} too low. If inflation jumps to 10% afterwards, it is {p(inf['total_reserve_vs_actual'])} too low.</li>
<li><b>It depends on the business.</b> For other liability, {p(b['othliab']['mack_actual_above'])} of insurers paid more than the top of the
range (5% expected). For personal auto, {p(b['ppauto']['mack_actual_below'])} paid less than the bottom.</li>
<li><b>Fancier did not help much.</b> The bootstrap's range held {p(a['boot_inside'])}, and the Bornhuetter-Ferguson method beat the chain
ladder about half the time ({p(1 - a['cl_closer_share'])}).</li>
</ul>

<h2>What this cannot tell you</h2>
<ul>
<li>One period only. The 2008 recession hit many insurers at once, so these are not {a['n']:.0f} independent tests.</li>
<li>Only insurers with complete records to 2016 are included, so companies that failed or merged may be missing.</li>
<li>I used paid claims alone. Real actuaries also use case estimates, claim counts and judgment, and may do better.</li>
<li>"Actual cost" means payments over ten years. Anything paid later is not counted.</li>
</ul>
</body></html>"""
    out = ROOT / "results" / "report.html"
    out.write_text(html)
    js = ("const {chromium}=require('playwright');(async()=>{const b=await chromium.launch();"
          "const p=await b.newPage();await p.goto('file://'+process.argv[1]);"
          "await p.pdf({path:process.argv[2],format:'Letter',printBackground:true,preferCSSPageSize:true});"
          "await b.close();})();")
    subprocess.run(["node", "-e", js, str(out), str(ROOT / "report.pdf")], check=True)
    print("wrote report.pdf")
    return 0


if __name__ == "__main__":
    sys.exit(main())
