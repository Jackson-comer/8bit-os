; tests every new pseudo-op on the real circuit; prints a digit per passed test
.equ TTY 0xFF00
.equ K 9
start:
    storei 12, TTY
; 1 jne
    ldi 5, R1
    jne R1, 5, fail
    jne R1, 6, ok1
    go fail
ok1: storei '1', TTY
; 2 jeqr / jner
    ldi 5, R2
    ldi 7, R3
    jner R1, R2, fail
    jeqr R1, R3, fail
    jner R1, R3, ok2a
    go fail
ok2a: jeqr R1, R2, ok2
    go fail
ok2: storei '2', TTY
; 3 jlti / jgti (signed)
    jlti R1, 5, fail
    jlti R1, 6, ok3a
    go fail
ok3a: jgti R1, 5, fail
    jgti R1, 4, ok3b
    go fail
ok3b: ldi 0xFD, R1
    jlti R1, 0, ok3
    go fail
ok3: storei '3', TTY
; 4 inc / dec (wraps)
    ldi 0xFF, R1
    inc R1
    jne R1, 0, fail
    dec R1
    jne R1, 0xFF, fail
    inc R1
    inc R1
    jne R1, 1, fail
    storei '4', TTY
; 5 storei / load / store
    storei 0x42, 0x0500
    load R2, 0x0500
    jne R2, 0x42, fail
    store R2, 0x0501
    load R3, 0x0501
    jne R3, 0x42, fail
    storei '5', TTY
; 6 xat with imm and reg
    ldi 0x12, R1
    xat 0x01, R1, 0x00
    ldi 'Z', RAM
    ldi 'Q', RAM
    xat 1, R1, 0
    mov RAM, R4
    mov RAM, R5
    jne R4, 'Z', fail
    jne R5, 'Q', fail
    storei '6', TTY
; 7 .equ
    ldi K, R1
    jne R1, 9, fail
    storei '7', TTY
    storei ' ', TTY
    storei 'O', TTY
    storei 'K', TTY
end: go end
fail: storei '!', TTY
    go end
