"""Click CLI + REPL entrypoint for cli-anything-whatsapp."""

import functools
import json
import sys

import click

from cli_anything.whatsapp import __version__
from cli_anything.whatsapp.core.service import WhatsAppService
from cli_anything.whatsapp.utils.errors import ActionRefusedError, WhatsAppError, exit_code_for
from cli_anything.whatsapp.utils.output import json_envelope, print_table
from cli_anything.whatsapp.utils.repl_skin import ReplSkin

_repl_mode_global = False
_repl_humanize_override = None


def _ctx():
    try:
        return click.get_current_context()
    except RuntimeError:
        return None


def _state():
    ctx = _ctx()
    if ctx is not None and getattr(ctx, "obj", None) is not None:
        return ctx.obj
    return None


def get_service():
    st = _state()
    if st is not None:
        if st.get("service") is None:
            humanize = st.get("humanize", None)
            st["service"] = WhatsAppService(humanize=humanize)
        return st["service"]
    return WhatsAppService()


def _json_output():
    st = _state()
    if st is not None:
        return bool(st.get("json", False))
    return False


def _repl_mode():
    st = _state()
    if st is not None:
        return bool(st.get("repl_mode", False))
    return _repl_mode_global


def out(data, message=""):
    if _json_output():
        click.echo(json.dumps(json_envelope(True, data=data), indent=2, default=str))
    else:
        if isinstance(data, list):
            if data and isinstance(data[0], dict):
                headers = []
                for r in data:
                    for k in r:
                        if k not in headers:
                            headers.append(k)
                print_table(headers, [[r.get(k) for k in headers] for r in data])
            else:
                for x in data:
                    click.echo(str(x))
        elif isinstance(data, dict):
            for k, v in data.items():
                click.echo(f"{k}: {v}")
        else:
            click.echo(str(data))
        if message:
            click.echo(message)


def handle_error(exc):
    code = exit_code_for(exc) if isinstance(exc, WhatsAppError) else 1
    if _json_output():
        click.echo(json.dumps(json_envelope(False, error=str(exc)), indent=2, default=str))
    else:
        click.echo(f"Error: {exc}", err=True)
    if not _repl_mode():
        sys.exit(code)


def cmd_error_handled(fn):
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except click.ClickException:
            raise
        except Exception as e:
            handle_error(e)

    return wrapper


class _JsonAwareGroup(click.Group):
    def _json_requested(self, args):
        return "--json" in (args or [])

    def make_context(self, info_name, args, parent=None, **extra):
        try:
            return super().make_context(info_name, args, parent=parent, **extra)
        except click.ClickException as e:
            if self._json_requested(args) or (parent is not None and getattr(parent, "params", {}).get("use_json")):
                click.echo(json.dumps(json_envelope(False, error=str(e)), indent=2, default=str))
                raise SystemExit(2)
            raise

    def invoke(self, ctx):
        try:
            return super().invoke(ctx)
        except click.ClickException as e:
            use_json = False
            try:
                use_json = bool(ctx.params.get("use_json")) if ctx is not None else False
            except Exception:
                use_json = False
            if not use_json:
                use_json = "--json" in (sys.argv[1:] if len(sys.argv) > 1 else [])
            if use_json:
                click.echo(json.dumps(json_envelope(False, error=str(e)), indent=2, default=str))
                raise SystemExit(2)
            raise


@click.group(cls=_JsonAwareGroup, invoke_without_command=True)
@click.option("--json", "use_json", is_flag=True, help="Output as JSON")
@click.option("--no-humanize", "no_humanize", is_flag=True, help="Disable humanized typing delays.")
@click.option("--version", is_flag=True, help="Show version")
@click.pass_context
def cli(ctx, use_json, no_humanize, version):
    global _repl_humanize_override
    ctx.ensure_object(dict)
    ctx.obj["json"] = use_json
    if no_humanize:
        humanize = False
    elif _repl_mode_global:
        humanize = _repl_humanize_override
    else:
        humanize = None
    ctx.obj["humanize"] = humanize
    ctx.obj["service"] = None
    ctx.obj["repl_mode"] = _repl_mode_global
    if version:
        click.echo(__version__)
        ctx.exit()
    if ctx.invoked_subcommand is None and not ctx.obj["repl_mode"] and "--help" not in sys.argv:
        _repl_humanize_override = False if no_humanize else None
        repl()


def repl():
    global _repl_mode_global
    _repl_mode_global = True
    skin = ReplSkin("whatsapp", version=__version__)
    skin.print_banner()
    while True:
        try:
            line = input("whatsapp> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not line:
            continue
        if line in ("exit", "quit"):
            break
        import shlex

        try:
            args = shlex.split(line)
        except ValueError as e:
            click.echo(f"Error: {e}", err=True)
            continue
        if not args:
            continue
        if args and all(a.startswith("-") for a in args):
            click.echo("Usage: <command> [args]", err=True)
            continue
        try:
            cli.main(args, standalone_mode=False)
        except SystemExit:
            pass
        except Exception as e:
            click.echo(f"Error: {e}", err=True)
    skin.print_goodbye()
    global _repl_humanize_override
    _repl_humanize_override = None
    _repl_mode_global = False


def _run_send(chat, message, confirm):
    svc = get_service()
    if not message.strip():
        handle_error(WhatsAppError("Message must not be empty."))
        return
    if not confirm:
        preview = svc.preview(chat, message)
        exc = ActionRefusedError("confirmation required")
        if _json_output():
            click.echo(json.dumps(json_envelope(False, data=preview, error=str(exc)), indent=2, default=str))
            if not _repl_mode():
                sys.exit(exit_code_for(exc))
        else:
            out(preview)
            click.echo(f"Error: {exc}", err=True)
            if not _repl_mode():
                sys.exit(exit_code_for(exc))
        return
    try:
        out(svc.send(chat, message, confirm=True))
    except Exception as e:
        handle_error(e)


@cli.command()
@cmd_error_handled
def status():
    out(get_service().status())


@cli.command()
@click.option("--window", "window", default=None, metavar="ID_OR_INDEX", help="Target Brave window: exact window id (preferred) or 0-based index from `windows`.")
@click.option("--new-window", is_flag=True, help="Open a new Brave window with WhatsApp Web (even if a WhatsApp tab exists).")
@cmd_error_handled
def ensure(window, new_window):
    if window is not None and new_window:
        msg = "--window and --new-window are mutually exclusive."
        if _json_output():
            click.echo(json.dumps(json_envelope(False, error=msg), indent=2, default=str))
            sys.exit(2)
        raise click.UsageError(msg)
    out(get_service().ensure(window=window, new_window=new_window))


@cli.command()
@cmd_error_handled
def windows():
    out(get_service().windows())


@cli.command()
@click.option("--unread", is_flag=True)
@click.option("--limit", type=int, default=50)
@cmd_error_handled
def chats(unread, limit):
    out(get_service().chats(unread=unread, limit=limit))


@cli.command()
@click.argument("chat")
@click.option("--limit", type=int, default=20)
@cmd_error_handled
def read(chat, limit):
    out(get_service().read(chat, limit=limit))


@cli.command()
@click.argument("query")
@click.option("--chat", default=None)
@click.option("--limit", type=int, default=None)
@click.option("--keep", is_flag=True)
@cmd_error_handled
def search(query, chat, limit, keep):
    out(get_service().search(query, chat=chat, limit=limit, keep=keep))


@cli.command("clear-search")
@cmd_error_handled
def clear_search():
    out(get_service().clear_search())


@cli.command()
@click.argument("chat")
@click.argument("message")
@click.option("--confirm", is_flag=True)
def send(chat, message, confirm):
    _run_send(chat, message, confirm)


@cli.command()
@click.argument("chat")
@click.argument("message")
@click.option("--confirm", is_flag=True)
def reply(chat, message, confirm):
    _run_send(chat, message, confirm)


def main():
    try:
        cli.main(standalone_mode=False)
    except click.ClickException as e:
        use_json = "--json" in sys.argv[1:]
        if use_json:
            click.echo(json.dumps(json_envelope(False, error=str(e)), indent=2, default=str))
        else:
            e.show()
        sys.exit(getattr(e, "exit_code", 2))
    except SystemExit:
        raise
    except Exception as e:
        handle_error(e)


if __name__ == "__main__":
    main()
