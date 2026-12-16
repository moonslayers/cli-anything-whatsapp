Output docs/demo.gif

Set Shell bash
Set Theme "Catppuccin Mocha"
Set FontFamily "CommitMono Nerd Font Mono"
Set FontSize 15
Set Width 1320
Set Height 680
Set Padding 18
Set TypingSpeed 45ms
Set CursorBlink false
Set MarginFill "#1e1e2e"
Set Margin 16

Hide
Type "export PS1='\[\e[1;32m\]❯\[\e[0m\] \[\e[1;34m\]whatsapp-cli\[\e[0m\] \[\e[1;33m\]~\[\e[0m\]$ '; export PATH=$PWD/docs/demo:$PATH; clear"
Enter
Sleep 300ms
Show

Type "cli-anything-whatsapp status"
Enter
Sleep 1300ms

Type "cli-anything-whatsapp --json windows | jq -c '.data[]|{index,window_id,focused,whatsapp_tabs}'"
Enter
Sleep 1300ms

Type "cli-anything-whatsapp --json ensure | jq -c '.data|{reused_existing,bound_verified,ui_state}'"
Enter
Sleep 1300ms

Type "cli-anything-whatsapp chats --limit 4"
Enter
Sleep 1400ms

Type "cli-anything-whatsapp read 'Alice' --limit 3"
Enter
Sleep 1500ms

Type "cli-anything-whatsapp search 'deploy' --limit 3"
Enter
Sleep 1500ms

Type "cli-anything-whatsapp clear-search"
Enter
Sleep 1100ms

Type "cli-anything-whatsapp send 'Alice' 'Running 5 min late!'"
Enter
Sleep 1600ms

Type "cli-anything-whatsapp reply 'Alice' 'No worries, see you soon!' --confirm"
Enter
Sleep 1800ms

Sleep 800ms
