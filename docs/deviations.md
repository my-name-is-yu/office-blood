# Where the output follows Office and not LibreOffice

One line each: the area, what Office does, and what LibreOffice does instead.

- XLSX number formats: a negative number that rounds to zero keeps its sign (`-0.00`); LibreOffice drops it.
- XLSX dates: day 1 is 1900-01-01, day 60 is 1900-02-29 and negative dates fill the cell with `#`; LibreOffice counts from 1899-12-30.
- XLSX times: seconds are rounded; LibreOffice cuts them off.
- XLSX `General`: at most 11 characters; LibreOffice shows up to 15 digits where the column has room.
