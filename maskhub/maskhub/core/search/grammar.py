"""
Defines a context-free grammar for parsing search queries.
Features:

    foobar                                         # Anonymous strings
    key:value key=value key = value                # Key-value pairs, whitespace ignored
    parent.grandparent=value                       # Properties of related tables
    parent.grandparent.meta["key"]["key"]=value    # JSON keys
    key<value key>value key~value                  # Operators
    key="escaped string"                           # Escaped strings
    key=1e2                                        # Scientific notation
    timestamp>01-01-2000                           # Dates
    key=true key=false key=null                    # Special values
    not key=value                                  # Negation

At some point in the future, in principle, we could add boolean logic:

    foo=bar and not (key=value or key2=value2)

But let's not tackle that yet!
"""

from lark import Lark, Transformer
from lark.exceptions import UnexpectedCharacters
from datetime import datetime
from collections import namedtuple

# flake8: noqa
GRAMMAR = """
start: _WS* [term (_WS term)*]

?term: body _WS*

?body: sort_option
     | filter    

filter: "!" condition           -> negated_condition
      | condition               -> condition

condition: path _WS? operator _WS? value           -> key_value
         | value                                   -> anonymous

sort_option: "sort" _WS? ":" _WS? path sort_order?
path: dot_path json_path
json_path: json_key*
dot_path: NAME ("." NAME)?
json_key: "[" ESCAPED_STRING "]"

operator: ":"               -> auto
        | "="               -> eq
        | "!="              -> ne
        | "<"               -> lt
        | ">"               -> gt
        | ">="              -> ge
        | "<="              -> le

value: ESCAPED_STRING       -> escaped_string
     | SIGNED_INT           -> int
     | SIGNED_FLOAT         -> float
     | DATE                 -> date
     | "true"               -> true
     | "false"              -> false
     | "null"               -> null
     | STRING               -> string

sort_order: "+"              -> increasing
          | "-"              -> decreasing
DATE: /\\d\\d\\d\\d-\\d\\d-\\d\\d/
NAME: ("_"|LETTER|DIGIT)+
STRING: ("_"|"-"|"."|LETTER|DIGIT)+

%import common.LETTER
%import common.DIGIT
%import common.SIGNED_FLOAT
%import common.SIGNED_INT
%import common.ESCAPED_STRING
%import common.WS -> _WS
"""


PARSER = Lark(GRAMMAR)
Filter = namedtuple("Filter", ["path", "operator", "value", "negated"])
OrderBy = namedtuple("OrderBy", ["path", "order"])


class SimpleTransformer(Transformer):
    """A transformer to render a query for debug purposes"""

    def start(self, s):
        """This is the root of the tree - just passthrough"""
        if s == [None]:
            return [], []
        return [i for i in s if type(i) is Filter], [i for i in s if type(i) is OrderBy]

    def anonymous(self, s):
        """An anonymous string, like "foobar" """
        return Filter(path=None, operator=":", value=s[0], negated=False)

    def key_value(self, s):
        """A key-value pair, like "key:value"""
        return Filter(path=s[0], operator=s[1], value=s[2], negated=False)

    def filter(self, s):
        """A filter"""
        return s[0]

    def condition(self, s):
        """A condition"""
        return s[0]

    def negated_condition(self, s):
        """A condition which has been negated"""
        return Filter(
            path=s[0].path, operator=s[0].operator, value=s[0].value, negated=True
        )

    def sort_option(self, s):
        """A special setting for sort order"""
        return OrderBy(path=s[0], order=s[1] if len(s) > 1 else "decreasing")

    def path(self, s):
        """A SQLAlchemy-like path, like "foo.bar["key"]["anotherkey"]"""
        return (s[0], s[1])

    def dot_path(self, s):
        """The dotted part of the path, like "foo.bar" """
        return s

    def json_path(self, s):
        """A sequence of JSON keys, like ["foo"]["bar"]"""
        return s

    def json_key(self, s):
        """A key for accessing JSONB properties"""
        return s[0]

    def string(self, s):
        """Just a regular old string"""
        return str(s[0])

    def escaped_string(self, s):
        """A string with quotes"""
        return str(s[0])

    def ESCAPED_STRING(self, s):
        """A string with quotes"""
        return str(s)[1:-1]

    def NAME(self, s):
        """A valid name - no spaces"""
        return str(s)

    def float(self, s):
        """A floating point number"""
        return float(s[0])

    def int(self, s):
        """An integer"""
        return int(s[0])

    def auto(self, s):
        """Auto operator"""
        return ":"

    def eq(self, s):
        """Equality"""
        return "="

    def lt(self, s):
        """Less than"""
        return "<"

    def gt(self, s):
        """Greater than"""
        return ">"

    def ge(self, s):
        """Greater than or equal"""
        return ">="

    def le(self, s):
        """Less than or equal to"""
        return "<="

    def ne(self, s):
        """Not equal to"""
        return "!="

    def date(self, s):
        """Parses a date (ISO 8601)"""
        return datetime.strptime(s[0], "%Y-%m-%d")

    def true(self, s):
        """True"""
        return True

    def false(self, s):
        """False"""
        return False

    def null(self, s):
        """False"""
        return None

    def increasing(self, s):
        """Increasing sort order"""
        return "increasing"

    def decreasing(self, s):
        """Decreasing sort order"""
        return "decreasing"


def parse(s):
    """Parses a string into terms and sort options"""
    tree = PARSER.parse(s or "")
    search_query = SimpleTransformer().transform(tree)
    return search_query


if __name__ == "__main__":
    print(PARSER.parse("hello world key=value").pretty())
