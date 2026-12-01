# SPA1 alphabet profiles (public, opt-in)

[PSWB's custom SPA1 alphabet codec](https://github.com/myon-bioinformatics/PySaiyanWeBoo/pull/338)
accepts any ordered set of stable Unicode codepoints. CCCC owns optional
**public, reusable profile assets**, *not* the codec itself, the research
input acquisition or a compression algorithm.

The initial opt-in example is [`profiles/spell-mixed-v1.json`](../profiles/spell-mixed-v1.json),
a 90-codepoint mix of hiragana, katakana, kanji and individual emoji. It
has schema `spell-alphabet-profile/1`, stable id
`PySaiyanWeBoo.spell.mixed-v1`, the exact `alphabet` and its full
UTF-8 SHA-256 `alphabet_sha256`.

## Register with the **existing** CCCC store, if publishing is approved

~~~sh
python -S cacherecycle.py put profiles/spell-mixed-v1.json \
  --id PySaiyanWeBoo.spell.mixed-v1 --mime application/json
python -S cacherecycle.py get PySaiyanWeBoo.spell.mixed-v1 \
  --out .cache/spell-profile.json
~~~

The checked-in profile is a **candidate asset**, not automatically part
of `store.jsonl`. CCCC's existing 6+ MB central store is intentionally
left unchanged by this PR; registering the new entry needs a separate
explicit `put` and reviewed store update. Until then consumers can
read `profiles/spell-mixed-v1.json` directly.

The profile must be treated as immutable once used for saves. Changing
even one character or its order requires a new ID/version, since the
decoder needs the same alphabet. The `alphabet_sha256` must match the
actual UTF-8 codepoints; `CCCC.put` additionally keeps SHA256 of the
*complete profile file*. The codec's own SPA1 header includes a shorter
alphabet fingerprint plus an accidental-corruption CRC32.

Profiles can also contain plain user-created alphabets, provided they
pass the codec's validation and are approved for public distribution.
Do not cache private or licensed scientific data as a public CCCC asset.
Those raw acquisitions belong in QueRyu.

Run without any external packages or network:

~~~sh
python -S -m unittest discover -s tests -p test_spell_profile.py -v
~~~
