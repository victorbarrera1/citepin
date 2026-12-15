#!/bin/sh
# Check a chatbot's summary of a lease against the lease itself.
# Exit code 1 means at least one quote or number is not in the PDF.
cd "$(dirname "$0")" || exit 2
citepin check lease.pdf answer.md --highlight
