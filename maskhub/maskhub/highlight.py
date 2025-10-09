from pygments import highlight
from pygments.lexers import PythonLexer, SqlLexer
from pygments.formatters import HtmlFormatter
from markupsafe import Markup

STYLE = "stata-light"


def init_app(app):
    """Initialize the app"""
    app.add_template_global(highlight_style, "highlight_style")
    app.add_template_global(highlight_code, "highlight_code")


def highlight_style():
    """Generate the CSS"""
    return Markup(HtmlFormatter(style=STYLE).get_style_defs(".highlight"))


def highlight_code(code, lexer="python"):
    """Highlights some code with pygments"""
    lexer = {"python": PythonLexer, "sql": SqlLexer}[lexer]
    return Markup(highlight(code.strip(), lexer(), HtmlFormatter(style=STYLE)))
