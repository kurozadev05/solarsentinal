"""NASA and partner data.

provider_http   requests with timeouts, retries and strict checks, shared by all providers
donki_*         space-weather events (CCMC DONKI)
helioviewer_*   solar images (Helioviewer Project)
jsoc_*          SHARP magnetic parameters (Stanford JSOC); not verified against the live server
repository      the only module that touches the database
sync            decides when stored data is fresh enough, and records every attempt
"""
