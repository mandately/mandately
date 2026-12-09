<!-- in docs/workspace-management/the-app.md: app 35 -->
## The look kit

A look is an agent's ask of the kind `test`: a person looks at a change before it merges, as a consent that says
`check: visual` asks. Its row in the Inbox has Open the look kit, which opens its page at `/looks/<issue>`. The page
reads the frames from your board as you, and shows:

- what is asked, its replies and who asked. A look that says nothing should change carries that badge. Each reply is
  a button, kept as you, as in the Inbox. A reply that ends in what you fill in, such as `changes: <what to fix>`, has
  its field: write what to fix, then press Changes;
- the reference: the `visual` line of the work's consent, with a link to it where it names one;
- each frame beside its frame before. The frames are the images of the latest comment on the work, or on its request,
  posted before the look was asked: what the box check posted, or the agent's own. The frames before are the base
  commit's, where the box check framed them (`cloud.before` in `connections.yml`), else the frames the last look on the
  same work was answered on. When that last look saw the same comment, because no box check posted new frames since,
  there are no frames before, and the page says so;
- under each frame, what the box check measured on it: text under AA contrast, spacing off your grid and colours outside
  your tokens, each with its examples. A frame no box check took says it was not measured;
- where the look says nothing should change, the comparison pixel by pixel: "No pixel changed", or how many changed and
  in which rows, and one line for the look: how many frames are the same, how many changed and how many were not
  compared, and why. A frame with no frame before counts as not compared. Any other look offers Compare pixel by
  pixel. Each comparison runs apart from the page, so a look of many frames leaves the page free.

The same kit is a command, for a person's deputy or a script: `mand look WX-7` prints it from your stack's ledger and
your board, `--frames <folder>` writes each frame and its frame before there, `--compare` compares each pair and
`--json` prints it as the page reads it. A comparison ends with the same one line for the look. A deputy answers on the board as its person would: `ok`, or `changes: ...`
with what to fix.
