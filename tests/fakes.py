"""In-memory fakes for the Protocol seams of webharvest.

Each fake records its calls and arrives with the slice that adds its seam
(for example a ``FakeFetcher`` for the ``Fetcher`` Protocol).
"""
