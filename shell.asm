; 8-bit shell for 8BITCPU_HIII_tty
; I/O page:  write FF00 = print a char    write FF01 = drop the key that was read
;            read  FFxx = key byte (bit 7 = a key is waiting, bits 0-6 = the char)
; registers: R1 string pointer, R2 char, R3 line length, R4 string page,
;            R5:R6 return address for printr, A/B scratch, X = slot 9 (result thrown away)
; memory:    code 0000-02FF, strings 0300, line buffer 0400

start:
    ldi 0xFF, MH
    ldi 0x00, ML
    ldi 12, RAM           ; char 12 clears the TTY
    print s_banner

prompt:
    ldi 0, R3             ; line length = 0
    print s_prompt

wait:
    ldi 0xFF, MH
    ldi 0x00, ML
waitloop:
    mov RAM, R2           ; read the key byte
    mov R2, A
    ldi 0, B
    alu CMP, X            ; signed compare: bit 7 set = negative = key waiting
    jmpc gotkey
    nop
    jmp waitloop
    nop

gotkey:
    ldi 0x01, ML
    mov R2, RAM           ; write FF01: drop this key
    mov R2, A
    ldi 0x80, B
    alu ADD, R2           ; clear bit 7 -> plain ASCII
    jeq R2, 10, enter
    jeq R2, 8, backspace
    mov R2, A
    ldi 32, B
    alu CMP, X
    jmpc wait             ; other control keys: ignore
    nop
    mov R3, A
    ldi 30, B
    alu CMP, X
    jmpc store            ; still room on the line
    nop
    jmp wait
    nop

store:
    ldi 0x04, MH          ; line[len] = char
    mov R3, ML
    mov R2, RAM
    mov R3, A
    ldi 1, B
    alu ADD, R3           ; len = len + 1
    ldi 0xFF, MH
    ldi 0x00, ML
    mov R2, RAM           ; echo it
    jmp waitloop
    nop

backspace:
    ldi 0, A
    mov R3, B
    alu CMP, X
    jmpc dobs             ; only if 0 < len
    nop
    jmp wait
    nop
dobs:
    mov R3, A
    ldi 1, B
    alu SUB, R3           ; len = len - 1
    ldi 0xFF, MH
    ldi 0x00, ML
    ldi 8, RAM            ; char 8 rubs out the last char on the TTY
    jmp waitloop
    nop

enter:
    ldi 0x04, MH
    mov R3, ML
    ldi 0, RAM            ; end the line with 0
    ldi 0xFF, MH
    ldi 0x00, ML
    ldi 10, RAM           ; newline
    ldi 0x04, MH
    ldi 0x00, ML
    mov RAM, R2           ; first letter picks the command
    jeq R2, 0, prompt     ; empty line
    jeq R2, 'h', help
    jeq R2, 'c', clear
    jeq R2, 'e', echo
    print s_what
    jmp prompt
    nop

help:
    print s_help
    jmp prompt
    nop

clear:
    ldi 0xFF, MH
    ldi 0x00, ML
    ldi 12, RAM
    jmp prompt
    nop

echo:
    ldi 5, A
    mov R3, B
    alu CMP, X
    jmpc doecho           ; "echo " plus at least one char
    nop
    jmp prompt
    nop
doecho:
    ldi 0x04, R4
    ldi 5, R1             ; text starts after "echo "
    call printr
    print s_nl
    jmp prompt
    nop

; printr: print the 0-terminated string at R4:R1, then jump back to R5:R6
printr:
    mov R4, MH
    mov R1, ML
    mov RAM, R2
    ldi 0, A
    mov R2, B
    alu CMP, X
    jmpc pchar            ; 0 < char
    nop
    ret
pchar:
    ldi 0xFF, MH
    ldi 0x00, ML
    mov R2, RAM           ; print it
    mov R1, A
    ldi 1, B
    alu ADD, R1           ; next char
    jmp printr
    nop

.org 0x300
s_banner: .str "8-BIT SHELL\ntype help\n"
s_prompt: .str "> "
s_help:   .str "help  clear  echo <text>\n"
s_what:   .str "?\n"
s_nl:     .str "\n"
