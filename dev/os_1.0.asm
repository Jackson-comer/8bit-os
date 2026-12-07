; 8-BIT OS for 8BITCPU_HIII_ide.circ: shell + files in XRAM + screen editor + an assembler that runs ON the CPU.
; build:  python asm.py os.asm   -> os.hex (load into the Dual Port RAM)
;
; memory:  0000-1FFF this code   2000-22FF tables + strings   2C00 variables
;          3000 line buffer (LB)  3100 line order table (OT)  3200 token (TK)  4000-4FFF label table
;          8000- programs made by the on-CPU assembler (run jumps there, a program ends with jmp 0)
; XRAM:    00:00:00 "FS"   00:01:f*16 file f name (11 chars max) + 0, byte 12 = line count  (f = 1..15)
;          f:00:k = physical line of line k     f:p:00.. = text of physical line p (1..100), ends with 0

.equ CODE_END 0x2000
.equ VARS 0x2C00
.equ LB 0x30
.equ OT 0x31
.equ TK 0x32
.equ SYM0 0x40
.equ SYMEND 0x50
.equ MAXL 100
.equ LINEW 36

.var P
.var WL
.var F
.var N
.var CUR
.var TOP
.var OCUR
.var OTOP
.var PCH
.var PCL
.var LN
.var PASS
.var SYP
.var SYO
.var NUMH
.var NUML
.var HB
.var LBY
.var OPC
.var ED_LEN
.var EM_H
.var EM_L
.var LS_F
.var RL_LEN
.var RL_MAX
.var DR_ROW
.var DR_K
.var AL_M
.var GI_C
.var NM_D

; ================= boot: keep the files if XRAM already holds a file system
boot:
    xat 0, 0, 0
    mov RAM, R1
    mov RAM, R2
    jne R1, 'F', cold
    jne R2, 'S', cold
    putc 10
    go shell
cold:
    putc 12
    call format
    print s_banner

; ================= shell
shell:
    putc '>'
    putc 32
    ldi 0, R1
    ldi LINEW, R3
    call readline
    putc 10
    storei 0, P
    call skipsp
    call word
    jz R1, shell
    ldi hi(t_cmds), R4
    ldi lo(t_cmds), R1
    call lookup
    jeq R1, 0, c_help
    jeq R1, 1, c_clear
    jeq R1, 2, c_echo
    jeq R1, 3, c_ls
    jeq R1, 4, c_ed
    jeq R1, 5, c_asm
    jeq R1, 6, c_run
    jeq R1, 7, c_rm
    print s_what
    go shell

c_help:
    print s_help
    go shell
c_clear:
    putc 12
    go shell
c_echo:
    call skipsp
    load R1, P
    ldi LB, R4
    call printr
    putc 10
    go shell
c_run:
    jmp 0x8000
    nop

c_ls:
    storei 1, LS_F
ls_l:
    load R2, LS_F
    mul R2, 16
    xat 0, 1, R2
    xr R1
    jz R1, ls_n
    xat 0, 1, R2
ls_c:
    xr R1
    jzp R1, ls_cnt
    putc R1
    go ls_c
ls_cnt:
    putc 32
    load R1, LS_F
    call fcount
    call puthex
    putc 10
ls_n:
    load R1, LS_F
    inc R1
    store R1, LS_F
    jne R1, 16, ls_l
    go shell

c_rm:
    call argname
    jz R1, usage
    call ffind
    jz R1, nofile
    mul R1, 16
    xat 0, 1, R1
    xw 0
    go shell
usage:
    print s_usage
    go shell
nofile:
    print s_nofile
    go shell

; ================= editor
c_ed:
    call argname
    jz R1, usage
    call ffind
    jnz R1, ed_go
    call fnew
    jnz R1, ed_go
    print s_full
    go shell
ed_go:
    store R1, F
    call oload
    storei 0, CUR
    storei 0, TOP
ed_draw:
    call draw
ed_key:
    call getkey
    jeq R1, 'j', ed_down
    jeq R1, 'k', ed_up
    jeq R1, 'J', ed_pgdn
    jeq R1, 'K', ed_pgup
    jeq R1, 'g', ed_top
    jeq R1, 'G', ed_bot
    jeq R1, 'e', ed_edit
    jeq R1, 'o', ed_below
    jeq R1, 'O', ed_ins
    jeq R1, 'd', ed_del
    jeq R1, 'a', ed_asm
    jeq R1, 'q', ed_quit
    go ed_key
ed_down:
    load R1, CUR
    inc R1
    go ed_mv
ed_up:
    load R1, CUR
    dec R1
    go ed_mv
ed_pgdn:
    load R1, CUR
    add R1, 10
    go ed_mv
ed_pgup:
    load R1, CUR
    sub R1, 10
    go ed_mv
ed_top:
    ldi 0, R1
    go ed_mv
ed_bot:
    ldi MAXL, R1
ed_mv:
    store R1, CUR
    call fixtop
    load R1, CUR
    load R2, OCUR
    jner R1, R2, ed_draw
    load R1, TOP
    load R2, OTOP
    jner R1, R2, ed_draw
    go ed_key
ed_edit:
    load R1, N
    jzp R1, ed_key
    load R1, CUR
    call getline
    store R1, ED_LEN
    ldi LB, R4
    ldi 0, R1
    call printr
    load R1, ED_LEN
    ldi LINEW, R3
    call readline
    load R1, CUR
    call putline
    go ed_draw
ed_below:
    load R1, N
    jz R1, ed_ins
    load R1, CUR
    inc R1
    store R1, CUR
ed_ins:
    load R1, N
    jeq R1, MAXL, ed_draw
    load R1, CUR
    call oinsert
    poke 0, LB, 0
    load R1, CUR
    call putline
    call fixtop
    call draw
    ldi 0, R1
    ldi LINEW, R3
    call readline
    jz R1, ed_insend
    load R1, CUR
    call putline
    load R1, CUR
    inc R1
    store R1, CUR
    go ed_ins
ed_insend:
    load R1, CUR
    call odelete
    load R1, CUR
    dec R1
    store R1, CUR
    call fixtop
    go ed_draw
ed_del:
    load R1, N
    jz R1, ed_key
    load R1, CUR
    call odelete
    call fixtop
    go ed_draw
ed_asm:
    call osave
    putc 12
    go asm_go
ed_quit:
    call osave
    putc 12
    go shell

; ================= assembler (runs on this CPU, writes the program at 8000 through the WORD port)
c_asm:
    call argname
    jz R1, usage
    call ffind
    jz R1, nofile
    store R1, F
    call oload
asm_go:
    storei 1, PASS
    call pass
    storei 2, PASS
    call pass
    print s_ok
    load R1, PCH
    call puthex
    load R1, PCL
    call puthex
    putc 10
    go shell
asm_err:                    ; R4:R1 = message. Print it with the line, back to the shell
    store R4, EM_H
    store R1, EM_L
    putc 10
    print s_err
    load R1, LN
    call puthex
    putc 58
    putc 32
    load R4, EM_H
    load R1, EM_L
    call printr
    putc 10
    ldi LB, R4
    ldi 0, R1
    call printr
    putc 10
    go shell

fn pass
    storei 0x80, PCH
    storei 0, PCL
    storei 0, LN
    load R1, PASS
    add R1, '0'
    putc R1
    load R1, PASS
    jne R1, 1, pa_l
    storei SYM0, SYP
    storei 0, SYO
pa_l:
    load R1, LN
    load R2, N
    jge R1, R2, pa_end
    putc '.'
    load R1, LN
    call getline
    call asmline
    load R1, LN
    inc R1
    store R1, LN
    go pa_l
pa_end:
    putc 10
    ret

fn asmline
    storei 0, P
    call skipsp
    jzp R1, al_ret
    jeq R1, 59, al_ret
    jeq R1, 46, al_dir
    call word
    jz R1, al_syn
    call skipsp
    jne R1, 58, al_ins
    load R1, PASS
    jne R1, 1, al_l2
    call symadd
al_l2:
    load R1, P
    inc R1
    store R1, P
    call skipsp
    jzp R1, al_ret
    jeq R1, 59, al_ret
    jeq R1, 46, al_dir
    call word
    jz R1, al_syn
al_ins:
    load R2, PASS
    jeq R2, 2, al_p2
    call pcinc
    go al_ret
al_p2:
    ldi hi(t_mn), R4
    ldi lo(t_mn), R1
    call lookup
    jeq R1, 255, al_badmn
    jeq R1, 0, al_nop
    jeq R1, 1, al_mov
    jeq R1, 2, al_ldi
    jeq R1, 3, al_alu
    jeq R1, 4, al_jmp
    jeq R1, 5, al_jr
    call getaddr
    ldi 0x70, R3
    go al_jj
al_jmp:
    call getaddr
    ldi 0x40, R3
al_jj:
    store R3, OPC
    load R1, NUMH
    store R1, HB
    load R1, NUML
    store R1, LBY
    go al_end
al_nop:
    ldi 0x00, R3
    go al_z
al_jr:
    ldi 0x50, R3
al_z:
    store R3, OPC
    storei 0, HB
    storei 0, LBY
    go al_end
al_mov:
    call getreg
    store R1, HB
    call comma
    call getreg
    store R1, LBY
    storei 0x10, OPC
    go al_end
al_ldi:
    call getimm
    store R1, HB
    call comma
    call getreg
    store R1, LBY
    storei 0x20, OPC
    go al_end
al_alu:
    call skipsp
    call word
    ldi hi(t_alu), R4
    ldi lo(t_alu), R1
    call lookup
    jeq R1, 255, al_badalu
    store R1, HB
    call comma
    call getreg
    store R1, LBY
    storei 0x30, OPC
al_end:
    call skipsp
    jz R1, al_emit
    jeq R1, 59, al_emit
    fail m_junk
al_emit:
    call emit
al_ret:
    ret
al_dir:                     ; .db N   .str "text"
    load R1, P
    inc R1
    store R1, P
    call word
    peek R1, TK, 0
    jeq R1, 'd', al_db
    jeq R1, 's', al_str
    fail m_dir
al_db:
    load R2, PASS
    jeq R2, 1, al_db1
    call getimm
    store R1, OPC
    storei 0, HB
    storei 0, LBY
    go al_end
al_db1:
    call pcinc
    go al_ret
al_str:
    call skipsp
    jne R1, 34, al_q
as_l:
    load R2, P
    inc R2
    store R2, P
    peek R1, LB, R2
    jzp R1, al_q
    jeq R1, 34, as_end
    store R1, OPC
    call put1
    go as_l
as_end:
    load R2, P
    inc R2
    store R2, P
    storei 0, OPC
    call put1
    call skipsp
    jzp R1, al_ret
    jeq R1, 59, al_ret
    fail m_junk
al_q:
    fail m_quote
al_syn:
    fail m_syntax
al_badmn:
    fail m_mnem
al_badalu:
    fail m_alu

fn getreg
    call skipsp
    call word
    ldi hi(t_reg), R4
    ldi lo(t_reg), R1
    call lookup
    jeq R1, 255, gr_bad
    peek R1, hi(t_regv), R1
    ret
gr_bad:
    fail m_reg

fn comma
    call skipsp
    jne R1, 44, cm_bad
    load R1, P
    inc R1
    store R1, P
    ret
cm_bad:
    fail m_comma

fn getimm
    call skipsp
    call word
    jz R1, gi_bad
    peek R1, TK, 0
    jeq R1, 39, gi_chr
    jlt R1, '0', gi_sym
    jlt R1, 58, gi_num
gi_sym:
    store R1, GI_C
    peek R2, TK, 2
    jne R2, '(', gi_bad
    call symname
    call symfind
    jz R1, gi_undef
    load R1, GI_C
    jeq R1, 'h', gi_hi
    jne R1, 'l', gi_bad
    load R1, NUML
    ret
gi_hi:
    load R1, NUMH
    ret
gi_chr:
    peek R1, TK, 1
    ret
gi_num:
    call number
    load R1, NUML
    ret
gi_bad:
    fail m_num
gi_undef:
    fail m_undef

fn getaddr
    call skipsp
    call word
    jz R1, ga_bad
    peek R1, TK, 0
    jlt R1, '0', ga_sym
    jlt R1, 58, ga_num
ga_sym:
    call symfind
    jz R1, ga_undef
    ret
ga_num:
    call number
    ret
ga_bad:
    fail m_addr
ga_undef:
    fail m_undef

fn number                   ; TK -> NUMH:NUML.  0x.. = hex (16 bit), else decimal (8 bit)
    storei 0, NUMH
    storei 0, NUML
    ldi 0, R4
    peek R1, TK, 1
    jne R1, 'x', nm_dec
    ldi 2, R4
nm_hex:
    peek R1, TK, R4
    jzp R1, nm_end
    call hexval
    store R1, NM_D
    ldi 4, R3
nm_sh:
    load R1, NUML
    load R2, NUMH
    add R2, R2
    jge R1, 0, nm_nc
    inc R2
nm_nc:
    add R1, R1
    store R1, NUML
    store R2, NUMH
    dec R3
    jnz R3, nm_sh
    load R1, NUML
    load R2, NM_D
    add R1, R2
    store R1, NUML
    inc R4
    go nm_hex
nm_dec:
    peek R1, TK, R4
    jzp R1, nm_end
    jlt R1, '0', nm_bad
    jge R1, 58, nm_bad
    sub R1, '0'
    load R2, NUML
    mul R2, 10
    add R2, R1
    store R2, NUML
    inc R4
    go nm_dec
nm_end:
    ret
nm_bad:
    fail m_num

leaf hexval                 ; R1 = hex digit char -> 0..15
    jlt R1, '0', hv_bad
    jlt R1, 58, hv_dig
    jlt R1, 'A', hv_bad
    jlt R1, 'G', hv_up
    jlt R1, 'a', hv_bad
    jlt R1, 'g', hv_lo
hv_bad:
    fail m_num
hv_dig:
    sub R1, '0'
    ret
hv_up:
    sub R1, 55
    ret
hv_lo:
    sub R1, 87
    ret

leaf symname                ; TK = "hi(name)" -> TK = "name"
    ldi 3, R1
    ldi 0, R2
sn_l:
    peek R3, TK, R1
    jzp R3, sn_end
    jeq R3, ')', sn_end
    poke R3, TK, R2
    inc R1
    inc R2
    go sn_l
sn_end:
    poke 0, TK, R2
    ret

fn symfind                  ; TK -> R1 = 1 and NUMH:NUML = address, or R1 = 0
    ldi SYM0, R3
    ldi 0, R4
sf_e:
    load R1, SYP
    jner R3, R1, sf_cmp
    load R1, SYO
    jeqr R4, R1, sf_no
sf_cmp:
    ldi 0, R5
    mov R4, R6
sf_c:
    peek R1, R3, R6
    peek R2, TK, R5
    jner R1, R2, sf_next
    jzp R1, sf_hit
    inc R5
    inc R6
    go sf_c
sf_hit:
    mov R4, R6
    add R6, 14
    peek R1, R3, R6
    store R1, NUMH
    inc R6
    peek R1, R3, R6
    store R1, NUML
    ldi 1, R1
    ret
sf_next:
    add R4, 16
    jnz R4, sf_e
    inc R3
    go sf_e
sf_no:
    ldi 0, R1
    ret

fn symadd                   ; label TK = PCH:PCL
    load R1, WL
    jge R1, 14, sa_long
    call symfind
    jnz R1, sa_dup
    load R3, SYP
    jeq R3, SYMEND, sa_full
    load R4, SYO
    ldi 0, R5
sa_c:
    peek R1, TK, R5
    poke R1, R3, R4
    inc R4
    inc R5
    jnz R1, sa_c
    load R4, SYO
    add R4, 14
    load R1, PCH
    poke R1, R3, R4
    inc R4
    load R1, PCL
    poke R1, R3, R4
    load R4, SYO
    add R4, 16
    store R4, SYO
    jnz R4, sa_end
    inc R3
    store R3, SYP
sa_end:
    ret
sa_long:
    fail m_long
sa_dup:
    fail m_dup
sa_full:
    fail m_full

leaf emit                   ; RAM[PC] = HB LBY OPC (24-bit word through the WORD port), PC + 1
    load R1, HB
    load R2, LBY
    load R3, OPC
    ldi 0xFD, MH
    ldi 1, ML
    mov R1, RAM
    mov R2, RAM
    mov R3, RAM
    ldi 2, ML
    ldi 0, RAM
    load R1, PCH
    load R2, PCL
    mov R1, MH
    mov R2, ML
    ldi 0, RAM
    go pc_up
fn put1                     ; one data word OPC: written in pass 2, counted in pass 1
    storei 0, HB
    storei 0, LBY
    load R1, PASS
    jeq R1, 1, p1_c
    call emit
    ret
p1_c:
    call pcinc
    ret

leaf pcinc
    load R1, PCH
    load R2, PCL
pc_up:
    inc R2
    store R2, PCL
    jnz R2, pc_end
    inc R1
    store R1, PCH
pc_end:
    ret

; ================= text input / output
fn readline                 ; LB holds R1 chars already shown; edit until Enter, at most R3 chars -> R1 = length
    store R1, RL_LEN
    store R3, RL_MAX
rl_l:
    call getkey
    jeq R1, 10, rl_done
    jeq R1, 8, rl_bs
    jlt R1, 32, rl_l
    load R2, RL_LEN
    load R3, RL_MAX
    jeqr R2, R3, rl_l
    poke R1, LB, R2
    putc R1
    inc R2
    store R2, RL_LEN
    go rl_l
rl_bs:
    load R2, RL_LEN
    jz R2, rl_l
    dec R2
    store R2, RL_LEN
    putc 8
    go rl_l
rl_done:
    load R1, RL_LEN
    poke 0, LB, R1
    ret

leaf getkey                 ; wait for a key -> R1
gk_l:
    ldi 0xFF, MH
    ldi 0, ML
    mov RAM, R1
    jlt R1, 0, gk_got
    go gk_l
gk_got:
    ldi 1, ML
    ldi 0, RAM
    sub R1, 0x80
    ret

leaf printr                 ; print the string at R4:R1
pr_l:
    mov R4, MH
    mov R1, ML
    mov RAM, R2
    jzp R2, pr_end
    putc R2
    inc R1
    jnz R1, pr_l
    inc R4
    go pr_l
pr_end:
    ret

leaf puthex                 ; print R1 as 2 hex digits (digit tables)
    peek R2, HEXH, R1
    putc R2
    peek R2, HEXL, R1
    putc R2
    ret

leaf skipsp                 ; skip spaces at LB[P] -> R1 = char there
    load R2, P
ss_l:
    peek R1, LB, R2
    jne R1, 32, ss_end
    inc R2
    go ss_l
ss_end:
    store R2, P
    ret

leaf word                   ; copy the word at LB[P] to TK -> R1 = WL = length
    load R2, P
    ldi 0, R3
    peek R1, LB, R2
    jne R1, 39, wd_l
    ldi 3, R4
wd_q:
    peek R1, LB, R2
    jzp R1, wd_end
    poke R1, TK, R3
    inc R2
    inc R3
    dec R4
    jnzp R4, wd_q
    go wd_end
wd_l:                       ; word chars: >= 60 (letters _), ' ( ), digits
    peek R1, LB, R2
    jlt 59, R1, wd_k
    jlt R1, 39, wd_end
    jlt R1, 42, wd_k
    jlt R1, 48, wd_end
    jlt R1, 58, wd_k
    go wd_end
wd_k:
    poke R1, TK, R3
    inc R2
    inc R3
    go wd_l
wd_end:
    poke 0, TK, R3
    store R2, P
    store R3, WL
    mov R3, R1
    ret

fn lookup                   ; find TK in the table at page R4, offset R1 (8-byte entries) -> R1 = index or 255
    ldi 0, R3
lk_e:
    peek R2, R4, R1
    jzp R2, lk_fail
    mov R1, R6
    ldi 0, R5
lk_c:
    peek R2, R4, R6
    peek B, TK, R5
    mov R2, A
    alu CMP, X
    jmpc lk_next
    nop
    peek A, TK, R5
    mov R2, B
    alu CMP, X
    jmpc lk_next
    nop
    jzp R2, lk_hit
    inc R5
    inc R6
    go lk_c
lk_next:
    add R1, 8
    inc R3
    go lk_e
lk_hit:
    mov R3, R1
    ret
lk_fail:
    ldi 255, R1
    ret

fn argname                  ; next word -> TK, R1 = length (0 if missing or longer than 11)
    call skipsp
    call word
    jge R1, 12, an_bad
    ret
an_bad:
    ldi 0, R1
    ret

; ================= files
leaf format
    xat 0, 0, 0
    xw 'F'
    xw 'S'
    ldi 1, R1
fm_l:
    mov R1, R2
    mul R2, 16
    xat 0, 1, R2
    xw 0
    inc R1
    jne R1, 16, fm_l
    ret

leaf ffind                  ; TK = name -> R1 = file number or 0
    ldi 1, R3
ff_l:
    mov R3, R2
    mul R2, 16
    xat 0, 1, R2
    ldi 0, R4
ff_c:
    xr R1
    peek R2, TK, R4
    jner R1, R2, ff_n
    jzp R1, ff_hit
    inc R4
    go ff_c
ff_n:
    inc R3
    jne R3, 16, ff_l
    ldi 0, R1
    ret
ff_hit:
    mov R3, R1
    ret

leaf fnew                   ; new empty file named TK -> R1 = file number or 0 (full)
    ldi 1, R3
fw_l:
    mov R3, R2
    mul R2, 16
    xat 0, 1, R2
    xr R1
    jz R1, fw_got
    inc R3
    jne R3, 16, fw_l
    ldi 0, R1
    ret
fw_got:
    xat 0, 1, R2
    ldi 0, R4
fw_c:
    peek R1, TK, R4
    xw R1
    inc R4
    jnz R1, fw_c
    add R2, 12
    xat 0, 1, R2
    xw 0
    xat R3, 0, 0
    ldi 1, R4
fw_o:
    xw R4
    inc R4
    jne R4, 101, fw_o
    mov R3, R1
    ret

leaf fcount                 ; R1 = file -> R1 = line count
    mul R1, 16
    add R1, 12
    xat 0, 1, R1
    xr R1
    ret

leaf oload                  ; N and the order table of file F -> RAM
    load R1, F
    mul R1, 16
    add R1, 12
    xat 0, 1, R1
    xr R1
    store R1, N
    load R1, F
    xat R1, 0, 0
    ldi 0, R2
ol_l:
    xr R1
    poke R1, OT, R2
    inc R2
    jne R2, MAXL, ol_l
    ret

leaf osave                  ; and back to XRAM
    load R1, F
    xat R1, 0, 0
    ldi 0, R2
os_l:
    peek R1, OT, R2
    xw R1
    inc R2
    jne R2, MAXL, os_l
    load R1, F
    mul R1, 16
    add R1, 12
    xat 0, 1, R1
    load R1, N
    xw R1
    ret

leaf oinsert                ; make room for a line at R1 (takes a free physical line), N + 1
    store R1, ED_LEN
    load R2, N
    peek R3, OT, R2
oi_l:
    load R1, ED_LEN
    jeqr R2, R1, oi_put
    mov R2, R4
    dec R4
    peek R1, OT, R4
    poke R1, OT, R2
    mov R4, R2
    go oi_l
oi_put:
    poke R3, OT, R2
    load R2, N
    inc R2
    store R2, N
    ret

leaf odelete                ; remove line R1 (its physical line goes back to the free end), N - 1
    mov R1, R2
    peek R3, OT, R2
    load R4, N
    dec R4
od_l:
    jeqr R2, R4, od_put
    mov R2, R1
    inc R1
    peek R1, OT, R1
    poke R1, OT, R2
    inc R2
    go od_l
od_put:
    poke R3, OT, R2
    store R4, N
    ret

leaf getline                ; line R1 of file F -> LB, R1 = length
    peek R2, OT, R1
    load R1, F
    xat R1, R2, 0
    ldi 0, R3
gl_l:
    xr R1
    poke R1, LB, R3
    jzp R1, gl_end
    inc R3
    go gl_l
gl_end:
    mov R3, R1
    ret

leaf putline                ; LB -> line R1 of file F
    peek R2, OT, R1
    load R1, F
    xat R1, R2, 0
    ldi 0, R3
pl_l:
    peek R1, LB, R3
    xw R1
    jzp R1, pl_end
    inc R3
    go pl_l
pl_end:
    ret

; ================= editor screen: 10 lines, status, input row
leaf fixtop                 ; clamp CUR to 0..N-1 and keep it on screen
    load R1, CUR
    load R2, N
    jlt R1, R2, ft_1
    mov R2, R1
    dec R1
ft_1:
    jge R1, 0, ft_2
    ldi 0, R1
ft_2:
    store R1, CUR
    load R2, TOP
    jlt R1, R2, ft_set
    add R2, 10
    jlt R1, R2, ft_end
    sub R1, 9
ft_set:
    store R1, TOP
ft_end:
    ret

fn draw
    putc 12
    storei 0, DR_ROW
dr_row:
    load R1, TOP
    load R2, DR_ROW
    add R1, R2
    store R1, DR_K
    load R2, N
    jge R1, R2, dr_nl
    call puthex
    load R1, DR_K
    load R2, CUR
    jner R1, R2, dr_sp
    putc '>'
    go dr_txt
dr_sp:
    putc 32
dr_txt:
    load R1, DR_K
    peek R2, OT, R1
    load R1, F
    xat R1, R2, 0
dr_c:
    xr R1
    jzp R1, dr_nl
    putc R1
    go dr_c
dr_nl:
    putc 10
    load R1, DR_ROW
    inc R1
    store R1, DR_ROW
    jne R1, 10, dr_row
    load R1, F
    mul R1, 16
    xat 0, 1, R1
dr_n:
    xr R1
    jzp R1, dr_st
    putc R1
    go dr_n
dr_st:
    putc 32
    load R1, CUR
    call puthex
    putc '/'
    load R1, N
    call puthex
    print s_edkeys
    putc 10
    load R1, CUR
    store R1, OCUR
    load R1, TOP
    store R1, OTOP
    ret

; ================= tables and text
.equ HEXH 0x26
.equ HEXL 0x27
.org 0x2200
t_cmds:
    .ent "help"
    .ent "clear"
    .ent "echo"
    .ent "ls"
    .ent "ed"
    .ent "asm"
    .ent "run"
    .ent "rm"
    .ent ""
t_mn:
    .ent "nop"
    .ent "mov"
    .ent "ldi"
    .ent "alu"
    .ent "jmp"
    .ent "jr"
    .ent "jmpc"
    .ent ""
t_alu:
    .ent "ADD"
    .ent "SUB"
    .ent "MUL"
    .ent "DIV"
    .ent "NEG"
    .ent "EXP"
    .ent "SQRT"
    .ent "ABS"
    .ent "CMP"
    .ent ""
.org 0x2300
t_reg:
    .ent "B"
    .ent "A"
    .ent "R6"
    .ent "R5"
    .ent "R4"
    .ent "R3"
    .ent "R2"
    .ent "R1"
    .ent "X"
    .ent "MH"
    .ent "ML"
    .ent "RAM"
    .ent ""
.org 0x2400
t_regv: .word 0
    .word 1
    .word 2
    .word 3
    .word 4
    .word 5
    .word 6
    .word 7
    .word 9
    .word 12
    .word 13
    .word 15
.org 0x2600
    .hextab
.org 0x2000
s_banner: .str "8-BIT OS     type help\n"
s_help: .str "ls  ed NAME  asm NAME  run  rm NAME\necho TEXT  clear   asm: .str .db\nin ed: j k move  J K page  g G ends\ne edit  o O add  d del  a asm  q quit\n"
s_what: .str "?\n"
s_usage: .str "need a name, 1-11 chars\n"
s_nofile: .str "no such file\n"
s_full: .str "no room\n"
s_ok: .str "ok  8000-"
s_err: .str "error line "
s_edkeys: .str "  jk e oO d a q"
m_syntax: .str "syntax"
m_mnem: .str "unknown instruction"
m_alu: .str "unknown ALU op"
m_reg: .str "bad register"
m_comma: .str "missing comma"
m_num: .str "bad number"
m_addr: .str "bad address"
m_undef: .str "undefined label"
m_long: .str "label too long"
m_dup: .str "label used twice"
m_full: .str "too many labels"
m_junk: .str "extra stuff at end"
m_dir: .str "unknown directive"
m_quote: .str "missing quote"
