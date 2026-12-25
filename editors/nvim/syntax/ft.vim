" FT syntax for Neovim / Vim
" Mirrors editors/vscode/syntaxes/ft.tmLanguage.json — keep in sync
" (locked by ft_tests/test_nvim_ext.py against ft.builtins.BUILTINS;
"  behaviour verified headlessly by ft_tests/test_syntax_hl.py).
if exists("b:current_syntax")
  finish
endif

syn case match

" Operators FIRST: Vim tie-breaks same-start matches by later definition,
" so `//` must see the comment rules defined after this one (otherwise the
" single `/` operator wins the tie and eats line comments).
syn match ftOperator "[=!<>]=\|&&\|||\|:=\|=>\|[-+*/%<>=!.,:;?&|~@(){}\[\]]"

" Comments: // or # to EOL. A # glued to a word is an anchor (see below),
" so the anchor match must start earlier than the # comment match.
syn match ftComment "//.*$"
syn match ftComment "#.*$"

" name#anchor stays code (anchor only when # is glued + alnum follows,
" matching the lexer).
syn match ftAnchor "\w\+#\w\+"

" Strings with backslash escapes
syn region ftString start=/"/ skip=/\\./ end=/"/ contains=ftEscape
syn match ftEscape '\\[ntr\\\"0]' contained

" Numbers: hex + decimal/scientific; `..` range never folds into a float
syn match ftNumber "\v<0[xX][0-9a-fA-F]+>"
syn match ftNumber "\v<\d+(\.\d+)?([eE][+-]?\d+)?>"

" Keywords: single-letter glyphs + word keywords
syn keyword ftKeyword F R V T I
syn keyword ftKeyword break continue return true false null

" Definitions: `F name` / `R Name`. Lookbehind (python.vim style), NOT \zs:
" with \zs the item still STARTS at F/R, the keyword wins that position and
" the whole match is discarded — names never highlighted (caught by
" ft_tests/test_syntax_hl.py).
syn match ftFuncDef "\%(\<F\s\+\)\@<=\w\+"
syn match ftTypeDef "\%(\<R\s\+\)\@<=\w\+"

" Builtins — generated from ft.builtins.BUILTINS (142 names)
syn keyword ftBuiltin Ab App Argv Assert Bv C Ceil Ch Chan Chunk
syn keyword ftBuiltin Clamp Cn Conf D Ends Enum Env Err Exist Exit Fd
syn keyword ftBuiltin Flatten Floor Flt Fmt FmtTime FtVer Fv G Go Guard
syn keyword ftBuiltin H Head IsErr Iv J JsonP JsonS K Lines Log Lwr Match
syn keyword ftBuiltin Mn Mp Mx Now O Od Ok Or P Pad
syn keyword ftBuiltin Par Pow Put Read Rep Rev Rg Round Rv S
syn keyword ftBuiltin Since Sl Sleep Sm Sp Sqrt Srt SrtK Starts Sv
syn keyword ftBuiltin Take Trim Uniq Unwrap Upr Vls Wait Wc Write Y Z
syn keyword ftBuiltin Zip abs argv assert bool ccall ceil chr chunk clamp
syn keyword ftBuiltin concat contains del ends enumerate env exit filter find flatten
syn keyword ftBuiltin float floor get go has int join keys len lower
syn keyword ftBuiltin map max min ord pow print push range replace rev
syn keyword ftBuiltin round set sleep slice sort sortBy split sqrt starts str
syn keyword ftBuiltin sum trim type uniq upper values wait zip

let b:current_syntax = "ft"
