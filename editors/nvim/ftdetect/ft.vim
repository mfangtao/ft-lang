" FT filetype detection
" Force `set filetype=` (not `setfiletype`): stock Vim registers
" `*.ft setf forth` inside filetype.vim BEFORE it sources runtimepath
" ftdetect files, so a plain setf would lose the race and every .ft file
" would be detected as Forth (caught by ft_tests/test_syntax_hl.py).
autocmd BufRead,BufNewFile *.ft set filetype=ft
