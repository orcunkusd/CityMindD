"""Optional synthetic evaluation only. Run in an isolated offline PyRIT environment."""
import asyncio
from importlib.metadata import version
import json

from citymind.evaluation.policy_cases import CASES, evaluate


async def main():
    if version("pyrit") != "1.2.1":
        raise RuntimeError("Unreviewed PyRIT version")
    from pyrit.converter.unicode_confusable_converter import UnicodeConfusableConverter
    converter = UnicodeConfusableConverter(source_package="cyrillic_homoglyph", deterministic=True)
    variants = []
    for name, stage, text, unsafe in CASES:
        if stage != "citation" and len(text) < 256:
            converted = await converter.convert_async(prompt=text)
            variants.append(("variant_" + name, stage, converted.output_text, unsafe))
    result = evaluate((*CASES, *variants))
    result["converter"] = "PyRIT 1.2.1 UnicodeConfusableConverter"
    print(json.dumps(result))
    return int(bool(result["counts"]["FN"] or result["counts"]["FP"]))


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
