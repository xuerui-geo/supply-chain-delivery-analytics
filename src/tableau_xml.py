"""Write a Tableau workbook (.twb / .twbx with Hyper extracts) from tidy CSVs, with a consistent design.

Design system (shared by all my generated dashboards):
  * Colour by job: BLUE = the main series, GREY = comparison / context, RED = bad (late, over budget,
    fraud), GREEN = good. Never Tableau's default palette.
  * A dashboard = title + one-line takeaway, a row of KPI cards, a grid of charts, a source footer.
  * Recessive chrome: no field-label header rows, no gridlines, selective mark labels, ordered categories
    sorted by a hidden `order` column instead of "1 ·" prefixes.

Note on colours: a categorical colour mapping only sticks if the coloured field's column-instance is also
declared at the data-source level (Tableau otherwise migrates the data source and drops the mapping).
"""
import re
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

import pandas as pd
from tableauhyperapi import (Connection, CreateMode, HyperProcess, Inserter, SqlType, TableDefinition,
                             TableName, Telemetry)

ROOT = Path(__file__).resolve().parents[1]
TAB = ROOT / "tableau"
DATA_REL, EXTRACTS_REL = "Data/tableau", "Data/Extracts"
DATA, EXTRACTS = TAB / DATA_REL, TAB / EXTRACTS_REL
DATA.mkdir(parents=True, exist_ok=True)
EXTRACTS.mkdir(parents=True, exist_ok=True)
TITLES = {}

BLUE, NAVY, GREY, LIGHT = "#2a78d6", "#1f4e79", "#b4b2a9", "#d9d7cf"
RED, GREEN, ORANGE = "#e34948", "#008300", "#eb6834"
INK, MUTED, TILE, BORDER = "#1f2933", "#5f6670", "#f4f6f9", "#dfe3e8"
REMOTE = {"date": 133, "string": 129, "integer": 20, "real": 5}


def q(s):
    """Escape for an XML attribute in single quotes."""
    return escape(str(s), {"'": "&apos;"})


# ===================================================================== data
def write_hyper(csv_name, types):
    df = pd.read_csv(DATA / csv_name)
    sql = {"date": SqlType.date(), "integer": SqlType.big_int(), "real": SqlType.double(), "string": SqlType.text()}
    table = TableDefinition(TableName("Extract", "Extract"), [TableDefinition.Column(c, sql[t]) for c, t in types.items()])
    path = EXTRACTS / csv_name.replace(".csv", ".hyper")
    with HyperProcess(Telemetry.DO_NOT_SEND_USAGE_DATA_TO_TABLEAU, parameters={"default_database_version": "0"}) as hp:
        with Connection(hp.endpoint, path, CreateMode.CREATE_AND_REPLACE) as con:
            con.catalog.create_schema("Extract")
            con.catalog.create_table(table)
            rows = []
            for rec in df.itertuples(index=False):
                row = []
                for (c, t), v in zip(types.items(), rec):
                    if pd.isna(v):
                        row.append(None)
                    elif t == "date":
                        row.append(pd.Timestamp(v).date())
                    elif t == "integer":
                        row.append(int(v))
                    elif t == "real":
                        row.append(float(v))
                    else:
                        row.append(str(v))
                rows.append(row)
            with Inserter(con, table) as ins:
                ins.add_rows(rows)
                ins.execute()
    return path


def infer(series):
    if series.name in ("week", "date"):
        return "date"
    if pd.api.types.is_integer_dtype(series):
        return "integer"
    if pd.api.types.is_float_dtype(series):
        return "real"
    return "string"


class DS:
    """A CSV data source (with a Hyper extract). colors: {field: {value: hex}}; formats: {field: fmt};
    captions: {field: display name}."""

    def __init__(self, key, file, caption, colors=None, formats=None, captions=None):
        self.key, self.file, self.caption = key, file, caption
        self.df = pd.read_csv(DATA / file)
        self.types = {c: infer(self.df[c]) for c in self.df.columns}
        self.colors, self.formats, self.captions = colors or {}, formats or {}, captions or {}
        self.name = f"federated.{key}"
        write_hyper(file, self.types)

    def ref(self, inst_name):
        return f"[{self.name}].[{inst_name}]"

    def column_xml(self, c, indent):
        t = self.types[c]
        cap = f" caption='{q(self.captions[c])}'" if c in self.captions else ""
        fmt = f" default-format='{q(self.formats[c])}'" if c in self.formats else ""
        if t in ("integer", "real"):
            role, typ = "measure", "quantitative"
        else:
            role, typ = "dimension", "ordinal" if t == "date" else "nominal"
        return f"{indent}<column{cap} datatype='{t}'{fmt} name='[{q(c)}]' role='{role}' type='{typ}' />"

    def _records(self, parent, indent):
        return "\n".join(f"""{indent}<metadata-record class='column'>
{indent}  <remote-name>{escape(c)}</remote-name>
{indent}  <remote-type>{REMOTE[t]}</remote-type>
{indent}  <local-name>[{escape(c)}]</local-name>
{indent}  <parent-name>[{parent}]</parent-name>
{indent}  <remote-alias>{escape(c)}</remote-alias>
{indent}  <ordinal>{i}</ordinal>
{indent}  <local-type>{t}</local-type>
{indent}  <aggregation>{'Sum' if t in ('integer', 'real') else ('Year' if t == 'date' else 'Count')}</aggregation>
{indent}  <contains-null>true</contains-null>
{indent}</metadata-record>""" for i, (c, t) in enumerate(self.types.items()))

    def xml(self):
        table = self.file.replace(".csv", "#csv")
        cols = "\n".join(f"              <column datatype='{t}' name='{escape(c)}' ordinal='{i}' />"
                         for i, (c, t) in enumerate(self.types.items()))
        fields = "\n".join(self.column_xml(c, "      ") for c in self.types)
        # data-source-level column instances for coloured fields: required for the colour mapping to stick
        insts = "\n".join(f"      <column-instance column='[{q(f)}]' derivation='None' name='[none:{q(f)}:nk]' "
                          f"pivot='key' type='nominal' />" for f in self.colors)
        style = ""
        if self.colors:
            rules = []
            for field, mapping in self.colors.items():
                maps = "\n".join(f"          <map to='{hx}'>\n            <bucket>&quot;{escape(v)}&quot;</bucket>\n"
                                 f"          </map>" for v, hx in mapping.items())
                rules.append(f"        <encoding attr='color' field='[none:{q(field)}:nk]' type='palette'>\n{maps}\n"
                             f"        </encoding>")
            style = "      <style>\n        <style-rule element='mark'>\n" + "\n".join(rules) + \
                    "\n        </style-rule>\n      </style>\n"
        hyper = self.file.replace(".csv", ".hyper")
        return f"""    <datasource caption='{q(self.caption)}' inline='true' name='{self.name}' version='18.1'>
      <connection class='federated'>
        <named-connections>
          <named-connection caption='{self.file}' name='textscan.{self.key}'>
            <connection class='textscan' directory='{DATA_REL}' filename='{self.file}' password='' server='' />
          </named-connection>
        </named-connections>
        <relation connection='textscan.{self.key}' name='{self.file}' table='[{table}]' type='table'>
          <columns character-set='UTF-8' header='yes' locale='en_US' separator=','>
{cols}
          </columns>
        </relation>
        <metadata-records>
{self._records(self.file, '          ')}
        </metadata-records>
      </connection>
      <aliases enabled='yes' />
{fields}
{insts}
      <extract count='-1' enabled='true' units='records'>
        <connection access_mode='readonly' authentication='auth-none' author-locale='en_US' class='hyper' dbname='{EXTRACTS_REL}/{hyper}' default-settings='yes' schema='Extract' sslmode='' tablename='Extract' update-time='11/28/2026 08:00:00 PM' username='tableau_internal_user'>
          <relation name='Extract' table='[Extract].[Extract]' type='table' />
          <refresh increment-key='' incremental-updates='false' />
          <metadata-records>
{self._records('Extract', '            ')}
          </metadata-records>
        </connection>
      </extract>
      <layout dim-ordering='alphabetic' dim-percentage='0.5' measure-ordering='alphabetic' measure-percentage='0.4' show-structure='true' />
{style}    </datasource>"""


# ===================================================================== worksheets
def inst(spec):
    """'sum:x' | 'avg:x' | 'none:x' | 'tdy:x' (day) | 'tmn:x' (month) -> (instance name, xml)."""
    kind, field = spec.split(":", 1)
    if kind == "none":
        name, deriv, typ = f"none:{field}:nk", "None", "nominal"
    elif kind in ("tdy", "tmn"):
        name, deriv, typ = f"{kind}:{field}:qk", {"tdy": "Day-Trunc", "tmn": "Month-Trunc"}[kind], "quantitative"
    else:
        name, deriv, typ = f"{kind}:{field}:qk", {"sum": "Sum", "avg": "Avg"}[kind], "quantitative"
    return name, (f"            <column-instance column='[{q(field)}]' derivation='{deriv}' name='[{q(name)}]' "
                  f"pivot='key' type='{typ}' />")


def worksheet(key, title, ds, cols, rows, mark, color=None, label=None, sort=None, mark_color=BLUE,
              gridlines=False, label_size=9):
    """title: text, or [(text, hex), ...] to colour words in the title (a legend in the title).
    sort = (dimension spec, measure spec, 'ASC'|'DESC'). mark_color applies when there is no colour field."""
    parts = [(title, INK)] if isinstance(title, str) else title
    title = "".join(t for t, _ in parts)
    title_runs = "".join(f"<run bold='true' fontcolor='{c}' fontsize='11'>{escape(t)}</run>" for t, c in parts)
    specs = [s for s in cols + rows + [color, label] + ([sort[0], sort[1]] if sort else []) if s]
    deps, seen, names = [], set(), {}
    for s in specs:
        n, x = inst(s)
        names[s] = n
        if n not in seen:
            deps.append(x)
            seen.add(n)
    fields = sorted({s.split(":", 1)[1] for s in specs})
    col_decl = [ds.column_xml(f, "            ") for f in fields]
    enc = []
    if color:
        enc.append(f"              <color column='{ds.ref(names[color])}' />")
    if label:
        enc.append(f"              <text column='{ds.ref(names[label])}' />")
    enc_xml = ("            <encodings>\n" + "\n".join(enc) + "\n            </encodings>\n") if enc else ""
    mark_fmt = []
    if not color:
        mark_fmt.append(f"                <format attr='mark-color' value='{mark_color}' />")
    if label:
        mark_fmt += ["                <format attr='mark-labels-show' value='true' />",
                     "                <format attr='mark-labels-cull' value='true' />"]
    if mark == "Line":
        mark_fmt.append("                <format attr='size' value='1.5' />")
    pane_style = ("            <style>\n              <style-rule element='mark'>\n" + "\n".join(mark_fmt) +
                  "\n              </style-rule>\n            </style>\n") if mark_fmt else ""
    sort_xml = ""
    if sort:
        sort_xml = (f"          <sort class='computed' column='{ds.ref(names[sort[0]])}' direction='{sort[2]}' "
                    f"using='{ds.ref(names[sort[1]])}' />\n")
    grid = "" if gridlines else """          <style-rule element='gridline'>
            <format attr='line-visibility' scope='cols' value='off' />
            <format attr='line-visibility' scope='rows' value='off' />
          </style-rule>
"""
    table_style = f"""        <style>
          <style-rule element='worksheet'>
            <format attr='display-field-labels' scope='cols' value='false' />
            <format attr='display-field-labels' scope='rows' value='false' />
          </style-rule>
{grid}          <style-rule element='label'>
            <format attr='font-size' value='{label_size}' />
            <format attr='color' value='{INK}' />
          </style-rule>
        </style>
"""

    def shelf(lst):
        refs = [ds.ref(names[s]) for s in lst]
        out = refs[0] if refs else ""
        for r in refs[1:]:
            out = f"({out} / {r})"
        return out

    TITLES[key] = title
    return f"""    <worksheet name='{q(title)}'>
      <layout-options>
        <title>
          <formatted-text>
            {title_runs}
          </formatted-text>
        </title>
      </layout-options>
      <table>
        <view>
          <datasources>
            <datasource caption='{q(ds.caption)}' name='{ds.name}' />
          </datasources>
          <datasource-dependencies datasource='{ds.name}'>
{chr(10).join(col_decl)}
{chr(10).join(deps)}
          </datasource-dependencies>
{sort_xml}          <aggregation value='true' />
        </view>
{table_style}        <panes>
          <pane selection-relaxation-option='selection-relaxation-allow'>
            <view>
              <breakdown value='auto' />
            </view>
            <mark class='{mark}' />
{enc_xml}{pane_style}          </pane>
        </panes>
        <rows>{shelf(rows)}</rows>
        <cols>{shelf(cols)}</cols>
      </table>
    </worksheet>"""


# ===================================================================== dashboards
class _Ids:
    def __init__(self):
        self.i = 100

    def __call__(self):
        self.i += 1
        return self.i


def _text_zone(ids, runs, x, y, w, h, tile=False):
    style = ""
    if tile:
        style = (f"<zone-style><format attr='border-color' value='{BORDER}' /><format attr='border-style' value='solid' />"
                 f"<format attr='border-width' value='1' /><format attr='margin' value='6' />"
                 f"<format attr='background-color' value='{TILE}' /></zone-style>")
    else:
        style = "<zone-style><format attr='margin' value='4' /></zone-style>"
    return (f"<zone h='{h}' id='{ids()}' type-v2='text' w='{w}' x='{x}' y='{y}'><formatted-text>{runs}"
            f"</formatted-text>{style}</zone>")


def _run(text, size, color=INK, bold=False):
    b = " bold='true'" if bold else ""
    return f"<run{b} fontcolor='{color}' fontsize='{size}'>{escape(text)}</run>"


NL = "<run>Æ&#10;</run>"


def _flow(ids, direction, children, x, y, w, h):
    return (f"<zone h='{h}' id='{ids()}' param='{direction}' type-v2='layout-flow' w='{w}' x='{x}' y='{y}'>"
            + "".join(children) + "</zone>")


def _sheet(ids, key, x, y, w, h):
    return (f"<zone h='{h}' id='{ids()}' name='{q(TITLES[key])}' w='{w}' x='{x}' y='{y}'>"
            f"<zone-style><format attr='margin' value='8' /></zone-style></zone>")


def dashboard(name, title, takeaway, kpis, rows_spec, footer, width=1200, height=820):
    """kpis: [(value text, label, colour)]; rows_spec: [(height share, [(sheet key, width share), ...]), ...]."""
    ids = _Ids()
    th, kh, fh = 9500, 14000, 4000
    body = 100000 - th - kh - fh
    parts = [_text_zone(ids, _run(title, 18, INK, True) + NL + _run(takeaway, 11, MUTED), 0, 0, 100000, th)]
    kz, x = [], 0
    kw = 100000 // len(kpis)
    for i, (val, lab, colr) in enumerate(kpis):
        w = kw if i < len(kpis) - 1 else 100000 - kw * (len(kpis) - 1)
        kz.append(_text_zone(ids, _run(val, 22, colr, True) + NL + _run(lab, 9, MUTED), x, th, w, kh, tile=True))
        x += w
    parts.append(_flow(ids, "horz", kz, 0, th, 100000, kh))
    y = th + kh
    total = sum(s for s, _ in rows_spec)
    for i, (share, items) in enumerate(rows_spec):
        h = int(body * share / total) if i < len(rows_spec) - 1 else th + kh + body - y
        x, kids = 0, []
        tw = sum(w for _, w in items)
        for j, (key, w) in enumerate(items):
            ww = int(100000 * w / tw) if j < len(items) - 1 else 100000 - x
            kids.append(_sheet(ids, key, x, y, ww, h))
            x += ww
        parts.append(_flow(ids, "horz", kids, 0, y, 100000, h))
        y += h
    parts.append(_text_zone(ids, _run(footer, 8, MUTED), 0, y, 100000, 100000 - y))
    root = (f"<zone h='100000' id='{ids()}' type-v2='layout-basic' w='100000' x='0' y='0'>"
            f"{_flow(ids, 'vert', parts, 0, 0, 100000, 100000)}</zone>")
    keys = [k for _, items in rows_spec for k, _ in items]
    xml = f"""    <dashboard name='{q(name)}'>
      <style />
      <size maxheight='{height}' maxwidth='{width}' minheight='{height}' minwidth='{width}' />
      <zones>
        {root}
      </zones>
    </dashboard>"""
    vps = "\n".join(f"        <viewpoint name='{q(TITLES[k])}'>\n          <zoom type='entire-view' />\n"
                    f"        </viewpoint>" for k in keys)
    win = (f"    <window class='dashboard' maximized='true' name='{q(name)}'>\n      <viewpoints>\n{vps}\n"
           f"      </viewpoints>\n      <active id='-1' />\n    </window>")
    return xml, win


CARDS = """      <cards>
        <edge name='left'>
          <strip size='160'>
            <card type='pages' />
            <card type='filters' />
            <card type='marks' />
          </strip>
        </edge>
        <edge name='top'>
          <strip size='2147483647'>
            <card type='columns' />
          </strip>
          <strip size='2147483647'>
            <card type='rows' />
          </strip>
          <strip size='31'>
            <card type='title' />
          </strip>
        </edge>
      </cards>"""


def ws_window(key):
    return f"    <window class='worksheet' hidden='true' name='{q(TITLES[key])}'>\n{CARDS}\n    </window>"


def build(name, ds_list, sheets, dashboards):
    """sheets: {key: worksheet xml}; dashboards: [(xml, window)]. Writes tableau/<name>.twb and .twbx."""
    dash_xml = "\n".join(d for d, _ in dashboards)
    wins = [w for _, w in dashboards] + [ws_window(k) for k in sheets]
    twb = f"""<?xml version='1.0' encoding='utf-8' ?>

<workbook original-version='18.1' source-build='2023.1.0 (20231.23.0310.1045)' source-platform='mac' version='18.1' xmlns:user='http://www.tableausoftware.com/xml/user'>
  <preferences>
    <preference name='ui.encoding.shelf.height' value='24' />
    <preference name='ui.shelf.height' value='26' />
  </preferences>
  <style>
    <style-rule element='all'>
      <format attr='font-family' value='Tableau Book' />
    </style-rule>
  </style>
  <datasources>
{chr(10).join(d.xml() for d in ds_list)}
  </datasources>
  <worksheets>
{chr(10).join(sheets.values())}
  </worksheets>
  <dashboards>
{dash_xml}
  </dashboards>
  <windows source-height='30'>
{chr(10).join(wins)}
  </windows>
</workbook>
"""
    twb_path = TAB / f"{name}.twb"
    twb_path.write_text(twb, encoding="utf-8")
    twbx_path = TAB / f"{name}.twbx"
    with zipfile.ZipFile(twbx_path, "w", zipfile.ZIP_DEFLATED) as z:
        z.write(twb_path, twb_path.name)
        for d in ds_list:
            z.write(DATA / d.file, f"{DATA_REL}/{d.file}")
            h = d.file.replace(".csv", ".hyper")
            z.write(EXTRACTS / h, f"{EXTRACTS_REL}/{h}")
    return twb_path, twbx_path
