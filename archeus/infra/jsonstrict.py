"""JSON for bytes that something judges (a pin, a seal, a hash, a record a check compares).

`json.loads` keeps the last of two equal keys, so the value parsed is not necessarily the
value the bytes hold first. `no_repeated_keys` is the object hook for those reads: a repeated
key raises ValueError, which every caller already turns into its own refusal.
"""


def no_repeated_keys(pairs):
    keys = [k for k, _ in pairs]
    if len(keys) != len(set(keys)):
        raise ValueError('a repeated key in a JSON object')
    return dict(pairs)
