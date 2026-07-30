"""Tool execution layer.

This package performs (or safely mocks) tool actions AFTER the WAF has
already allowed/confirmed a request. It does not re-implement security
policy decisions, but each tool defensively refuses obviously destructive
raw operations as a last-resort safety net.
"""
