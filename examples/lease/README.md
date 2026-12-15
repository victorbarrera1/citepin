# Example: a chatbot summarizes a lease

`lease.pdf` is a made-up three-page lease (`make_pdf.py` builds it with reportlab).
`answer.md` is the kind of summary a chatbot gives when you paste the lease in: it looks right,
cites pages, and four of its seven claims have a problem.

```bash
./demo.sh          # or: citepin check lease.pdf answer.md --highlight
```

| Claim in `answer.md` | What citepin finds |
|---|---|
| Rent quote (p. 1) | verified |
| "The late fee is $50" | not found: the lease says $75.00 |
| Deposit quote (p. 1) | wrong page: it is on p. 2 |
| Pets quote and "$300" (p. 2) | verified |
| "The Landlord may enter … at any time to inspect them" | not found: the lease requires 24 hours of notice |
| Early termination "30 days" (p. 3) | close, 94%: the lease says 60 |

Open `lease.citepin.pdf` afterwards to see each claim highlighted where it really is.
