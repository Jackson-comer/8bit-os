; XRAM demo: copy a string from main RAM (0300) into XRAM at 052000,
; then set the address again and print it back out of XRAM.
; XRAM ports: write FE00 = shift one address byte in (high, mid, low)
;             FE01 = data at that address (read or write), then address + 1

start:
    ldi 0xFF, MH
    ldi 0x00, ML
    ldi 12, RAM            ; clear screen
    ldi 0xFE, MH
    ldi 0x00, ML
    ldi 0x05, RAM          ; XRAM address = 05 20 00
    ldi 0x20, RAM
    ldi 0x00, RAM
    ldi lo(s_msg), R1
copy:
    ldi 0x03, MH
    mov R1, ML
    mov RAM, R2            ; char from main RAM
    ldi 0xFE, MH
    ldi 0x01, ML
    mov R2, RAM            ; into XRAM (address +1)
    mov R1, A
    ldi 1, B
    alu ADD, R1
    ldi 0, A
    mov R2, B
    alu CMP, X
    jmpc copy              ; until the ending 0 is copied too
    nop
    ldi 0x00, ML           ; FE00: same XRAM address again
    ldi 0x05, RAM
    ldi 0x20, RAM
    ldi 0x00, RAM
show:
    ldi 0xFE, MH
    ldi 0x01, ML
    mov RAM, R2            ; byte from XRAM (address +1)
    ldi 0, A
    mov R2, B
    alu CMP, X
    jmpc put               ; 0 < char
    nop
done:
    jmp done
    nop
put:
    ldi 0xFF, MH
    ldi 0x00, ML
    mov R2, RAM            ; print it
    jmp show
    nop

.org 0x300
s_msg: .str "hello from XRAM 052000\n"
