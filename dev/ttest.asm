; TIMER test: snapshot, print the 3 bytes in hex, wait, again
    poke 0, 0xFC, 0
    peek R1, 0xFC, 0
    call ph
    peek R1, 0xFC, 1
    call ph
    peek R1, 0xFC, 2
    call ph
    putc 32
    ldi 0, R3
w:  inc R3
    jnz R3, w
    poke 0, 0xFC, 0
    peek R1, 0xFC, 0
    call ph
    peek R1, 0xFC, 1
    call ph
    peek R1, 0xFC, 2
    call ph
    poke 0, 0xFC, 0
    peek R1, 0xFC, 3
    call ph
h:  go h
leaf ph
    peek R2, 0x26, R1
    putc R2
    peek R2, 0x27, R1
    putc R2
    ret
.org 0x2600
    .hextab
