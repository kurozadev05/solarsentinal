"""Turn raw observations into a labelled dataset. Run as `python -m preprocessing.pipeline`.

readers    load raw files and refuse anything that does not match its documented schema
cleaning   UTC times, region numbers, duplicates, invalid values, units
labelling  attach leak-free 24-hour flare targets
pipeline   run the steps, account for every row, write data/processed/
"""


class VerificationError(RuntimeError):
    """Columns, values or labels could not be verified, so processing must stop."""
