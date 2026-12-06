# 90-second demo script

Live app: see the Render link in the README / handoff. Everything below also works offline with `filingtrace serve`.

**0:00 to 0:12, the claim.** Open **Review brief**. "JPMorgan's consumer, excluding credit card, nonaccrual loans rose 747 million to 4,673 in FY2025. The net flow swung by 1,024: additions up 1,281, reductions up only 257." Point at the badge: *34/34 controls pass*, digest `2c9cfc8d…`.

**0:12 to 0:30, where the number came from.** Click the underlined **4,673**. The evidence pane opens beside the table. It shows the FY2025 10-K, accession `0001628280-26-008131`, printed page 116, row "Ending balance", column "2025", the document SHA-256, and the actual filing table with that cell highlighted. "No number in this app is typed in. Each one is a parsed cell with a byte offset into the SEC document."

**0:30 to 0:45, does it add up?** Go to **Roll-forward**. Published vs recomputed, line by line: RF-1 reductions sum, RF-2 net change, RF-3 ending balance, each with zero variance. Switch to **Year over year** to show the +1,281 / −257 decomposition, then the category breakdown, where Returned to performing is 31.9% of reductions.

**0:45 to 1:05, same year, two filings.** Go to **Comparative**. FY2024 as first published (FY2024 10-K) vs the comparative column in the FY2025 10-K: 10 of 10 lines match. Turn on **Local test mode** and pick *Balanced comparative drift*. The banner flips to TEST DATA. Two rows break; only CV-1 fires, because the drift keeps every total intact. Switch to *Roll-forward break*: RF-1/2/3 fire and CV-1 does not. "Two different failure modes, caught by two disjoint controls."

**1:05 to 1:25, take it with you.** Turn test mode off and go to **Evidence & exports**. "Downloads are refused while test data is active." Download `tieout.xlsx`. The workbook holds the reported constants and live formulas, so changing a cell in Excel re-flags the break. The memo is one page. CSV and manifest carry the same digest.

**1:25 to 1:30, close.** "`filingtrace verify` reproduces this digest from the pinned excerpts or from SEC.gov. The deployed image will not build unless it does."
