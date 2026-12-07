; 8-BIT OS 1.2 for 8BITCPU_HIII_sys.circ (TIMER + RTC boxes; runs on _ide.circ too, minus those): shell + files in XRAM + screen editor + an assembler that runs ON the CPU.
; build:  python asm.py os.asm   -> os.hex (load into the Dual Port RAM)
;
; memory:  0000-1FFF this code   2000-22FF tables + strings   2C00 variables
;          3000 line buffer (LB)  3100 line order table (OT)  3200 token (TK)  4000-4FFF label table
;          3300 decimal digits (DGP), 33F0 WORD-port probe word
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
.var LASTH
.var LASTL
.var N2
.var N1
.var N0
.var T2
.var T1
.var T0
.var PD_K
.var PD_N
.var FS_N
.var FS_H
.var FS_L
.var DV_X
.var DV_W
.var DV_T
.var FR_H
.var FR_L
.var TKEY
.var TZN
.var DV_R
.var U2
.var U1
.var U0
.var B2
.var B1
.var B0
.var BF
.var D2
.var D1
.var D0
.var M2
.var M1
.var M0
.var DV_K
.var SB0
.var SB1
.var HZS
.var H2
.var H1
.var H0
.var CV_H
.var CV_L
.var CV_OK
.var CDH
.var CDL
.var YO
.var Y4
.var MO
.var DY
.var YH
.var YL

; ================= boot: keep the files if XRAM already holds a file system
boot:
    call bootclk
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
    jeq R1, 8, c_fetch
    jeq R1, 9, c_mem
    jeq R1, 10, c_up
    jeq R1, 11, c_devs
    jeq R1, 12, c_top
    jeq R1, 13, c_time
    jeq R1, 14, c_tz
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
    load R1, PCH
    store R1, LASTH
    load R1, PCL
    store R1, LASTL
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

; ================= system info: fetch  mem  up  devs  top  time  tz
.code
.equ DGP 0x33               ; page for the 8 decimal digits (and the WORD probe word at 33F0)

c_up:
    call upsnap
    print s_up
    call puptime
    print s_upr
    load R1, T2
    store R1, N2
    load R1, T1
    store R1, N1
    load R1, T0
    store R1, N0
    call pdec
    print s_cyc
    call thex
    putc ')'
    putc 10
    print s_spd
    call phz
    print s_hz
    go shell

c_time:
    call rsnap
    call ptime
    putc 32
    call ptz
    putc 10
    go shell

c_tz:                           ; tz         show the timezone
    call skipsp                 ; tz -5      set it (whole hours, -12..14)
    jz R1, tz_show
    storei 0, TZN
    jne R1, '-', tz_d
    storei 1, TZN
    load R1, P
    inc R1
    store R1, P
tz_d:
    ldi 0, R3
    ldi 0, R4
tz_l:
    load R2, P
    peek R1, LB, R2
    jlt R1, '0', tz_e
    jgti R1, '9', tz_e
    mul R3, 10
    sub R1, '0'
    add R3, R1
    inc R4
    inc R2
    store R2, P
    jlt R4, 3, tz_l
    go tz_bad
tz_e:
    jz R4, tz_bad
    jnz R1, tz_bad
    load R1, TZN
    jz R1, tz_pos
    jgti R3, 12, tz_bad
    ldi 0, R1
    sub R1, R3
    mov R1, R3
    go tz_set
tz_pos:
    jgti R3, 14, tz_bad
tz_set:
    store R3, tz_cur
    poke R3, 0xFB, 1
    storei 0, CV_OK
tz_show:
    call ptz
    putc 10
    go shell
tz_bad:
    print s_tzbad
    go shell

c_mem:
    print s_m1
    call ramfree
    call pdec
    print s_m2
    ldi hi(os_end), R1
    call puthex
    ldi lo(os_end), R1
    call puthex
    print s_m3
    call pprog
    print s_m4
    call fsinfo
    load R1, FS_N
    call pd8
    print s_m5
    load R1, FS_H
    load R2, FS_L
    call pd16
    print s_m6
    go shell

c_devs:
    call devprobe
    print s_d0
    print s_d1
    peek R1, 0xFF, 0                ; look at the keyboard without taking the key
    jge R1, 0, dv_idle
    print s_dkey
    peek R1, 0xFF, 0
    sub R1, 0x80
    putc R1
    putc 39
    go dv_x
dv_idle:
    print s_didle
dv_x:
    putc 10
    print s_d2
    load R1, DV_X
    call okmiss
    print s_d3
    load R1, DV_W
    call okmiss
    print s_d4
    load R1, DV_T
    call okmiss
    load R1, DV_T
    jz R1, dv_end
    print s_dat
    call thex
dv_end:
    putc 10
    print s_d5
    load R1, DV_R
    call okmiss
    load R1, DV_R
    jz R1, dv_e2
    putc ','
    putc 32
    call rsnap
    call phms
    putc 32
    call ptz
dv_e2:
    putc 10
    go shell

c_fetch:
    call devprobe
    call fsinfo
    print s_a0
    print s_f0
    print s_a1
    print s_f1
    print s_a2
    print s_f2
    print s_a3
    print s_f3
    call upsnap
    call phz
    print s_hz
    print s_a4
    print s_f4
    call ramfree
    call pdec
    print s_f4b
    print s_a5
    print s_f5
    call pprog
    print s_a6
    print s_f6
    load R1, FS_N
    call pd8
    print s_f6b
    load R1, FS_H
    load R2, FS_L
    call pd16
    print s_f6c
    print s_a6
    print s_ftm
    call rsnap
    peek R1, 0xFB, 0
    call pd2
    putc ':'
    peek R1, 0xFB, 1
    call pd2
    putc 32
    call pdate
    putc 10
    print s_a6
    print s_f7
    call puptime
    putc 32
    putc 32
    load R1, T2
    store R1, N2
    load R1, T1
    store R1, N1
    load R1, T0
    store R1, N0
    call pdec
    print s_f7b
    print s_a6
    print s_f8
    load R1, DV_X
    jz R1, fe_w
    print s_xram
fe_w:
    load R1, DV_W
    jz R1, fe_t
    print s_word
fe_t:
    load R1, DV_T
    jz R1, fe_c
    print s_timer
fe_c:
    load R1, DV_R
    jz R1, fe_c2
    print s_rtc
fe_c2:
    putc 10
    print s_a6
    print s_f9
    go shell

c_top:                          ; live view, redraws until q
    storei 0, FR_H
    storei 0, FR_L
    storei 45, TKEY             ; '-' = no key yet
tp_l:
    call devprobe
    call fsinfo
    putc 12
    print s_t0
    print s_ttm
    call rsnap
    call phms
    putc 32
    call pdate
    putc 10
    print s_t1
    call tsnap
    call pdec
    print s_t1b
    call thex
    putc ')'
    putc 10
    print s_t2
    load R1, FR_H
    load R2, FR_L
    call pd16
    putc 10
    print s_t3
    load R1, TKEY
    putc R1
    print s_t3b
    peek R1, 0xFF, 0
    jge R1, 0, tp_e
    print s_t3c
    go tp_k
tp_e:
    print s_t3d
tp_k:
    putc 10
    print s_t4
    call ramfree
    call pdec
    print s_t4b
    print s_t5
    load R1, FS_N
    call pd8
    print s_f6b
    load R1, FS_H
    load R2, FS_L
    call pd16
    print s_f6c
    print s_t6
    load R1, DV_X
    call okmiss
    putc 32
    load R1, DV_W
    call okmiss
    putc 32
    load R1, DV_T
    call okmiss
    putc 32
    load R1, DV_R
    call okmiss
    putc 10
    load R1, FR_L                   ; frame + 1 (16 bits)
    inc R1
    store R1, FR_L
    jnz R1, tp_p
    load R1, FR_H
    inc R1
    store R1, FR_H
tp_p:
    peek R1, 0xFF, 0                ; poll the keyboard: q quits, any other key is shown
    jge R1, 0, tp_l
    ldi 1, ML
    ldi 0, RAM
    sub R1, 0x80
    jeq R1, 'q', tp_q
    jge R1, 32, tp_s
    ldi '?', R1
tp_s:
    store R1, TKEY
    go tp_l
tp_q:
    putc 12
    go shell

leaf tsnap                      ; snapshot the TIMER -> N2 N1 N0 and T2 T1 T0 (cycles since reset)
    poke 0, 0xFC, 0
    peek R1, 0xFC, 0
    store R1, N2
    store R1, T2
    peek R1, 0xFC, 1
    store R1, N1
    store R1, T1
    peek R1, 0xFC, 2
    store R1, N0
    store R1, T0
    ret

fn thex                         ; print T2 T1 T0 as 6 hex digits
    load R1, T2
    call puthex
    load R1, T1
    call puthex
    load R1, T0
    call puthex
    ret

leaf pd8                        ; print R1 (0..255) in decimal
    ldi 0, R2
    store R2, N2
    store R2, N1
    store R1, N0
    go pdec
leaf pd16                       ; print R1:R2 (16 bits) in decimal
    storei 0, N2
    store R1, N1
    store R2, N0
leaf pdec                       ; print N2:N1:N0 (24 bits) in decimal. Shift-and-add into 8 digits, no divide
    ldi 0, R1
pd_z:
    poke 0, DGP, R1
    inc R1
    jne R1, 8, pd_z
    storei 24, PD_K
    storei 8, PD_N
pd_sk:                              ; skip zero high bytes (fewer shifts): while N2 = 0 and bits left > 8
    load R1, N2
    jnz R1, pd_bit
    load R1, PD_K
    jeq R1, 8, pd_bit
    sub R1, 8
    store R1, PD_K
    ldi 5, R2                       ; 16 bits need 5 digits, 8 bits need 3
    jne R1, 8, pd_n
    ldi 3, R2
pd_n:
    store R2, PD_N
    load R1, N1
    store R1, N2
    load R1, N0
    store R1, N1
    storei 0, N0
    go pd_sk
pd_bit:
    load R1, N2                     ; R4 = top bit, N2:N1:N0 <<= 1
    ldi 0, R4
    jge R1, 0, pd_b1
    ldi 1, R4
pd_b1:
    add R1, R1
    load R2, N1
    jge R2, 0, pd_b2
    inc R1
pd_b2:
    store R1, N2
    add R2, R2
    load R3, N0
    jge R3, 0, pd_b3
    inc R2
pd_b3:
    store R2, N1
    add R3, R3
    store R3, N0
    ldi 0, R2                       ; digits = digits * 2 + bit
pd_d:
    peek R1, DGP, R2
    add R1, R1
    add R1, R4
    ldi 0, R4
    jlt R1, 10, pd_s
    sub R1, 10
    ldi 1, R4
pd_s:
    poke R1, DGP, R2
    inc R2
    load R3, PD_N
    jner R2, R3, pd_d
    load R1, PD_K
    dec R1
    store R1, PD_K
    jnz R1, pd_bit
    ldi 7, R2                       ; skip leading zeros (keep the last digit)
pd_lz:
    jz R2, pd_p
    peek R1, DGP, R2
    jnz R1, pd_p
    dec R2
    go pd_lz
pd_p:
    peek R1, DGP, R2
    add R1, '0'
    putc R1
    jz R2, pd_end
    dec R2
    go pd_p
pd_end:
    ret

leaf ramfree                    ; free RAM words -> N2 N1 N0:  65536 - OS area 0000-4FFF - program 8000-end
    load R1, LASTH                  ;  = 3000 - end (16 bits); no program yet: end = 8000
    load R2, LASTL
    jnz R1, rf_1
    ldi 0x80, R1
rf_1:
    ldi 0, R3
    sub R3, R2
    ldi 0x30, R4
    sub R4, R1
    jz R2, rf_2
    dec R4
rf_2:
    storei 0, N2
    store R4, N1
    store R3, N0
    ret

fn pprog                        ; "8000-801E 31 words" or "none" + newline
    load R1, LASTH
    jnz R1, pp_1
    print s_none
    ret
pp_1:
    print s_8000
    load R1, LASTH
    call puthex
    load R1, LASTL
    call puthex
    putc 32
    load R1, LASTH
    sub R1, 0x80
    load R2, LASTL
    call pd16
    print s_words
    ret

fn fsinfo                       ; FS_N = files in use, FS_H:FS_L = lines in all of them
    storei 0, FS_N
    storei 0, FS_H
    storei 0, FS_L
    storei 1, LS_F
fi_l:
    load R2, LS_F
    mul R2, 16
    xat 0, 1, R2
    xr R1
    jz R1, fi_n
    load R1, FS_N
    inc R1
    store R1, FS_N
    load R1, LS_F
    call fcount
    load R2, FS_L
    mov R2, R3
    add R2, R1
    store R2, FS_L
    jge R3, 0, fi_n                 ; carry: old low byte >= 128 and new one < 128 (adds are < 128)
    jlt R2, 0, fi_n
    load R1, FS_H
    inc R1
    store R1, FS_H
fi_n:
    load R1, LS_F
    inc R1
    store R1, LS_F
    jne R1, 16, fi_l
    ret

fn devprobe                     ; poll the devices -> DV_X, DV_W, DV_T = 1 if they answer
    xat 0, 0, 8                     ; XRAM: write 5A A5 at 00:00:08, read the first back
    xw 0x5A
    xw 0xA5
    xat 0, 0, 8
    xr R1
    storei 0, DV_X
    jne R1, 0x5A, dp_w
    storei 1, DV_X
dp_w:
    poke 0, 0xFD, 1                 ; WORD port: word 00 00 5A, armed, stored at 33F0, low byte back
    poke 0, 0xFD, 1
    poke 0x5A, 0xFD, 1
    poke 0, 0xFD, 2
    poke 0, DGP, 0xF0
    peek R1, DGP, 0xF0
    storei 0, DV_W
    jne R1, 0x5A, dp_t
    storei 1, DV_W
dp_t:
    call tsnap                      ; TIMER: two snapshots must differ
    load R3, N0
    call tsnap
    load R1, N0
    storei 0, DV_T
    jeqr R1, R3, dp_e
    storei 1, DV_T
dp_e:
    call rsnap                      ; RTC: the epoch's high byte is never 0 (after 1970)
    peek R1, 0xFB, 6
    storei 0, DV_R
    jz R1, dp_r
    storei 1, DV_R
dp_r:
    ret

fn okmiss                       ; R1 = 1 -> "ok", 0 -> "MISSING"
    jz R1, om_0
    print s_ok2
    ret
om_0:
    print s_miss
    ret

; ================= real-time clock (RTC box, page FB) + 24-bit arithmetic
leaf rsnap                      ; snapshot the RTC: reads of FB00.. then belong to one moment
    poke 0, 0xFB, 0
    ret

fn bootclk                      ; every boot: timezone -> RTC.  First boot: remember the start time
    load R1, tz_cur
    poke R1, 0xFB, 1
    load R1, BF
    jnz R1, bc_e
    call rsnap
    peek R1, 0xFB, 7
    store R1, B2
    peek R1, 0xFB, 8
    store R1, B1
    peek R1, 0xFB, 9
    store R1, B0
    storei 1, BF
bc_e:
    ret

leaf sbb                        ; R1 = R1 - R2 - R3 (R3 = borrow in, 0/1) -> R3 = borrow out. Keeps R2
    mov R1, A
    ldi 0x80, B
    alu ADD, R4                     ; unsigned compare = signed compare with the top bits flipped
    mov R2, A
    ldi 0x80, B
    alu ADD, B
    mov R4, A
    alu CMP, X
    jmpc sb_lt
    nop
    jeqr R1, R2, sb_eq
    ldi 0, R4
    go sb_do
sb_lt:
    ldi 1, R4
    go sb_do
sb_eq:
    mov R3, R4
sb_do:
    sub R1, R2
    sub R1, R3
    mov R4, R3
    ret

fn div24                        ; N2:N1:N0 / D2:D1:D0 -> quotient N2:N1:N0, remainder M2:M1:M0 (D < 2^23)
    storei 0, M2
    storei 0, M1
    storei 0, M0
    storei 24, DV_K
dv_l:
    load R1, N2                     ; N <<= 1, top bit -> R4
    ldi 0, R4
    jge R1, 0, dv_a
    ldi 1, R4
dv_a:
    add R1, R1
    load R2, N1
    jge R2, 0, dv_b
    inc R1
dv_b:
    store R1, N2
    add R2, R2
    load R3, N0
    jge R3, 0, dv_c
    inc R2
dv_c:
    store R2, N1
    add R3, R3
    store R3, N0
    load R1, M2                     ; M = M << 1 | that bit
    add R1, R1
    load R2, M1
    jge R2, 0, dv_d
    inc R1
dv_d:
    store R1, M2
    add R2, R2
    load R3, M0
    jge R3, 0, dv_e
    inc R2
dv_e:
    store R2, M1
    add R3, R3
    add R3, R4
    store R3, M0
    ldi 0, R3                       ; try M - D
    load R1, M0
    load R2, D0
    call sbb
    store R1, SB0
    load R1, M1
    load R2, D1
    call sbb
    store R1, SB1
    load R1, M2
    load R2, D2
    call sbb
    jnz R3, dv_n                    ; borrow: M < D, quotient bit 0
    store R1, M2
    load R1, SB1
    store R1, M1
    load R1, SB0
    store R1, M0
    load R1, N0
    inc R1
    store R1, N0
dv_n:
    load R1, DV_K
    dec R1
    store R1, DV_K
    jnz R1, dv_l
    ret

fn upsnap                       ; TIMER + RTC snapshots: T = cycles, U = seconds since the first boot
    call tsnap
    call rsnap
    ldi 0, R3
    peek R1, 0xFB, 9
    load R2, B0
    call sbb
    store R1, U0
    peek R1, 0xFB, 8
    load R2, B1
    call sbb
    store R1, U1
    peek R1, 0xFB, 7
    load R2, B2
    call sbb
    store R1, U2
    ret

fn puptime                      ; print U seconds as H:MM:SS
    load R1, U2
    store R1, N2
    load R1, U1
    store R1, N1
    load R1, U0
    store R1, N0
    storei 0, D2
    storei 0x0E, D1                 ; 3600
    storei 0x10, D0
    call div24
    load R1, N1
    load R2, N0
    call pd16
    putc ':'
    load R1, M2
    store R1, N2
    load R1, M1
    store R1, N1
    load R1, M0
    store R1, N0
    storei 0, D1
    storei 60, D0
    call div24
    load R1, N0
    call pd2
    putc ':'
    load R1, M0
    call pd2
    ret

fn phz                          ; measure the CPU speed over one RTC second and print it (cycles per second)
    call rsnap
    peek R1, 0xFB, 2
    store R1, HZS
hz_1:                               ; wait for the next second to start
    call rsnap
    peek R1, 0xFB, 2
    load R2, HZS
    jeqr R1, R2, hz_1
    store R1, HZS
    call tsnap
    load R1, T2
    store R1, H2
    load R1, T1
    store R1, H1
    load R1, T0
    store R1, H0
hz_2:                               ; and for the one after
    call rsnap
    peek R1, 0xFB, 2
    load R2, HZS
    jeqr R1, R2, hz_2
    call tsnap
    ldi 0, R3                       ; cycles in between
    load R1, T0
    load R2, H0
    call sbb
    store R1, N0
    load R1, T1
    load R2, H1
    call sbb
    store R1, N1
    load R1, T2
    load R2, H2
    call sbb
    store R1, N2
    call pdec
    ret

leaf pd2                        ; print R1 (0..99) as 2 digits (tens by subtraction: cheap)
    ldi '0', R2
p2_l:
    jlt R1, 10, p2_e
    sub R1, 10
    inc R2
    go p2_l
p2_e:
    putc R2
    add R1, '0'
    putc R1
    ret

fn phms                         ; print the RTC snapshot as HH:MM:SS
    peek R1, 0xFB, 0
    call pd2
    putc ':'
    peek R1, 0xFB, 1
    call pd2
    putc ':'
    peek R1, 0xFB, 2
    call pd2
    ret

fn ptime                        ; HH:MM:SS Sun 2026-12-06
    call phms
    putc 32
    call pdate
    ret

fn ptz                          ; UTC, UTC+2, UTC-5
    print s_utc
    load R1, tz_cur
    jz R1, pz_e
    jlt R1, 0, pz_n
    putc '+'
    call pd8
    go pz_e
pz_n:
    putc '-'
    ldi 0, R2
    sub R2, R1
    mov R2, R1
    call pd8
pz_e:
    ret

fn pdate                        ; Sun 2026-12-06 (from the RTC snapshot)
    peek R1, 0xFB, 3
    mul R1, 4
    add R1, lo(t_wday)
    ldi hi(t_wday), R4
    call printr
    putc 32
    call civil
    load R1, YO                     ; year as 19|20 and 2 digits (to 2099)
    jlt R1, 0, pt_20                ; YO >= 128 (2098+)
    jlt R1, 30, pt_19
pt_20:
    ldi 20, R1
    call pd2
    load R1, YO
    sub R1, 30
    go pt_y
pt_19:
    ldi 19, R1
    call pd2
    load R1, YO
    add R1, 70
pt_y:
    call pd2
    putc '-'
    load R1, MO
    call pd2
    putc '-'
    load R1, DY
    call pd2
    ret

fn civil                        ; RTC days since 1970 -> YH:YL year, MO month, DY day  (worked out once a day)
    peek R1, 0xFB, 4
    peek R2, 0xFB, 5
    load R3, CV_OK
    jz R3, cv_go
    load R3, CV_H
    jner R1, R3, cv_go
    load R3, CV_L
    jner R2, R3, cv_go
    go cv_ret
cv_go:
    store R1, CV_H
    store R1, CDH
    store R2, CV_L
    store R2, CDL
    storei 1, CV_OK
    storei 0, YO
    storei 2, Y4                    ; 1970 mod 4
cq_l:                               ; whole 4-year blocks first (1461 = 05B5 days, true until 2100)
    ldi 0, R3
    load R1, CDL
    ldi 0xB5, R2
    call sbb
    store R1, SB0
    load R1, CDH
    ldi 0x05, R2
    call sbb
    jnz R3, cy_l
    store R1, CDH
    load R1, SB0
    store R1, CDL
    load R1, YO
    add R1, 4
    store R1, YO
    go cq_l
cy_l:                               ; take whole years off: 365, or 366 when Y4 = 0
    ldi 0x6D, R2
    load R1, Y4
    jnz R1, cy_1
    ldi 0x6E, R2
cy_1:
    ldi 0, R3
    load R1, CDL
    call sbb
    store R1, SB0
    load R1, CDH
    ldi 1, R2
    call sbb
    jnz R3, cy_e
    store R1, CDH
    load R1, SB0
    store R1, CDL
    load R1, YO
    inc R1
    store R1, YO
    load R1, Y4
    inc R1
    jne R1, 4, cy_2
    ldi 0, R1
cy_2:
    store R1, Y4
    go cy_l
cy_e:
    storei 0, MO
cm_l:                               ; then whole months
    load R1, MO
    add R1, lo(t_mlen)
    peek R2, hi(t_mlen), R1
    load R1, MO
    jne R1, 1, cm_1
    load R1, Y4
    jnz R1, cm_1
    ldi 29, R2
cm_1:
    ldi 0, R3
    load R1, CDL
    call sbb
    store R1, SB0
    load R1, CDH
    ldi 0, R2
    call sbb
    jnz R3, cm_e
    store R1, CDH
    load R1, SB0
    store R1, CDL
    load R1, MO
    inc R1
    store R1, MO
    go cm_l
cm_e:
    load R1, MO
    inc R1
    store R1, MO
    load R1, CDL
    inc R1
    store R1, DY
    load R1, YO                     ; year = 1970 (07B2) + YO
    add R1, 0xB2
    store R1, YL
    ldi 7, R2
    load R1, YO
    jlt R1, 0x4E, cv_y
    ldi 8, R2
cv_y:
    store R2, YH
cv_ret:
    ret

os_end: .word 0             ; last word of the OS code (mem shows it)

; ================= tables and text
.equ HEXH 0x26
.equ HEXL 0x27
.org 0x2500
t_cmds:
    .ent "help"
    .ent "clear"
    .ent "echo"
    .ent "ls"
    .ent "ed"
    .ent "asm"
    .ent "run"
    .ent "rm"
    .ent "fetch"
    .ent "mem"
    .ent "up"
    .ent "devs"
    .ent "top"
    .ent "time"
    .ent "tz"
    .ent ""
.org 0x2200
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
s_banner: .str "8-BIT OS 1.2   type help or fetch\n"
s_help: .str "ls  ed NAME  asm NAME  run  rm NAME\nfetch mem up devs top  time  tz [-5]\necho TEXT  clear\nin ed: j k move  J K page  g G ends\ne edit  o O add  d del  a asm  q quit\n"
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

.org 0x2800                 ; system info text
s_a0: .str "   ||||||   "
s_a1: .str " .--------. "
s_a2: .str "-|  8BIT  |-"
s_a3: .str "-|   OS   |-"
s_a4: .str " '--------' "
s_a5: .str "   ||||||   "
s_a6: .str "            "
s_f0: .str "root@logisim\n"
s_f1: .str "------------\n"
s_f2: .str "os    8-BIT OS 1.2\n"
s_f3: .str "cpu   HIII 8-bit, "
s_f4: .str "ram   "
s_f4b: .str " of 65536 free\n"
s_f5: .str "prog  "
s_f6: .str "disk  "
s_f6b: .str "/15 files, "
s_f6c: .str " lines\n"
s_f7: .str "up    "
s_f7b: .str " cyc\n"
s_f8: .str "dev   kbd"
s_f9: .str "cache none (RAM = 1 cycle)\n"
s_xram: .str " xram"
s_word: .str " word"
s_timer: .str " tmr"
s_rtc: .str " rtc"
s_none: .str "none\n"
s_8000: .str "8000-"
s_words: .str " words\n"
s_ok2: .str "ok"
s_miss: .str "MISSING"
s_up: .str "up     "
s_upr: .str " since boot\ncycles "
s_cyc: .str " (hex "
s_m1: .str "ram   65536 words, free "
s_m2: .str "\nos    code 0000-"
s_m3: .str "\n      data 2000-2BFF 2C00-4FFF\nprog  "
s_m4: .str "xram  16M bytes, files "
s_m5: .str "/15\n      lines "
s_m6: .str " of 1500\ncache none: RAM answers in 1 cycle\n"
s_d0: .str "dev    port  state\n"
s_d1: .str "tty    FF00  ok\nkbd    FF00  "
s_dkey: .str "key waiting '"
s_didle: .str "empty"
s_d2: .str "xram   FE00  "
s_d3: .str "\nword   FD01  "
s_d4: .str "\ntimer  FC00  "
s_dat: .str ", at "
s_t0: .str "TOP  live, any key shows, q quits\n"
s_t1: .str "up     "
s_t1b: .str " cycles ("
s_t2: .str "frame  "
s_t3: .str "key    "
s_t3b: .str "     kbd "
s_t3c: .str "waiting"
s_t3d: .str "empty"
s_t4: .str "free   "
s_t4b: .str " words\n"
s_t5: .str "disk   "
s_t6: .str "devs   xram/word/tmr/rtc "
s_ftm: .str "time  "
s_ttm: .str "time   "
s_spd: .str "speed  "
s_hz: .str " Hz\n"
s_utc: .str "UTC"
s_tzbad: .str "tz -12..14  (hours, e.g. tz -5)\n"
s_d5: .str "rtc    FB00  "
.org 0x2440
t_wday: .str "Thu"
    .str "Fri"
    .str "Sat"
    .str "Sun"
    .str "Mon"
    .str "Tue"
    .str "Wed"
.org 0x2460
t_mlen: .word 31
    .word 28
    .word 31
    .word 30
    .word 31
    .word 30
    .word 31
    .word 31
    .word 30
    .word 31
    .word 30
    .word 31
.org 0x2470
tz_cur: .word 0xFB              ; timezone in hours (FB = -5, New York winter); tz N changes it
