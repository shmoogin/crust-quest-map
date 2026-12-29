"""Park / shop filter for Crust Quest — the AUTHORITATIVE rule the live build uses.

Extracted verbatim from pipeline/merge_v2.py (lines 76-80), which built the live data.json.
The original standalone park_rule.py lived in the lost ephemeral /home/claude/cq/scripts/ and
was never pushed; this is its faithful reconstruction from the live pipeline.

    is_nonspot(*texts) -> True if the combined text names a skatepark / skate plaza / pumptrack /
    skate shop AND is NOT rescued by an EXT_KEEP exception.

EXT_KEEP rescues: DIY (any spelling), FDR, BQE, Under-the-K / Kosciuszko bridge, Mayo (MD),
abandoned / ruin, 70s, "not a skatepark", Trinity (skate/mews/square), Blue Banks, Cassidy,
Ramsay, Storrow, Palmyra, Curtis Bay, UN Plaza / UN Skate Plaza, EMC Park, Campion (Montreal).

Source TYPE codes are applied in merge_v2.py's keep/drop step, NOT here:
  smap spotType 1/2 = skatepark, 3 = pumptrack, 4 = BMX -> DROP ; 5 = street, 6 = DIY -> KEEP ; 7 = shop -> DROP
  skateapp type Park/SkatePark/Shop -> DROP ; Street/Diy/Private -> KEEP
  shinner tag 'park' -> DROP (unless 'diy') ; 'shop' -> DROP
Order of application: EXT_KEEP first, then is_nonspot / type codes, then "IF UNSURE, KEEP IT".
"""
import re

EXT_PARK = re.compile(
    r'skate ?park|skateboard ?park|skate ?plaza|skateplaza|pump ?track|skate ?shop|'
    r'skateshop|skateboard shop|skate store|board ?shop|house of vans', re.I)

EXT_KEEP = re.compile(
    r"\bd\.?\s?i\.?\s?y(?:\.|'?s\b|\b)|\bdo[- ]it[- ]yourself\b|\bfdr\b|\bbqe\b|under the k\b|"
    r"\bk[- ]?bridge\b|kosciuszko|\bmayo\b|abandon|ruin|\b70s\b|not a skate ?park|"
    r"trinity (?:skate|mews|square)|blue banks|cassidy|ramsay|storrow|palmyra|curtis bay|"
    r"un plaza|un skate plaza|emc park|campion", re.I)


def is_nonspot(*texts):
    t = ' '.join(str(x) for x in texts if x)
    return bool(EXT_PARK.search(t)) and not EXT_KEEP.search(t)


if __name__ == '__main__':
    for s in ['Little Scobie Skatepark', 'FDR DIY', 'Trinity Skate Spot',
              'Palmyra Skate Plaza', 'Eliot Skatepark', 'Blue Banks']:
        print(f'{"DROP" if is_nonspot(s) else "KEEP"}  {s}')
