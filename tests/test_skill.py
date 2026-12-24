"""SKILL.md (DECISIONS §138): the root skill file that AI assistants and the
AI Video Production OS marketplace load. Its frontmatter must parse as strict
YAML, and it may only name commands, options and MCP tools that exist, and
must name all of them. And the skill in .claude/skills (DECISIONS §563)."""

import argparse
import ast
import os
import re
import unittest

from oncemore import cli, contract
from oncemore.mcp import Server

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def skill():
    with open(os.path.join(ROOT, "SKILL.md"), encoding="utf-8") as f:
        return f.read()


def frontmatter(text):
    """The frontmatter's `key: value` lines as a dict (plain or quoted
    scalars only, which is all SKILL.md uses)."""
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise AssertionError("SKILL.md does not start with a --- frontmatter block")
    fields = {}
    for line in m.group(1).split("\n"):
        key, sep, value = line.partition(": ")
        if not (sep and re.fullmatch(r"[a-z][a-z_-]*", key)):
            raise AssertionError(f"not a `key: value` line: {line!r}")
        quoted = len(value) >= 2 and value[0] == value[-1] and value[0] in "'\""
        if not quoted and (": " in value or " #" in value or value[:1] in "[]{}&*!|>%@`#'\"-?:,"):
            raise AssertionError(f"{key}: needs quoting for a strict YAML parser")
        fields[key] = value[1:-1] if quoted else value
    return fields


def subcommands():
    parser = cli.make_parser()
    action = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    return action.choices


class TestFrontmatter(unittest.TestCase):
    def test_name_and_description(self):
        fm = frontmatter(skill())
        self.assertEqual(set(fm), {"name", "description"})
        self.assertEqual(fm["name"], contract.SKILL_ID)
        self.assertRegex(fm["name"], r"^[a-z0-9-]{1,64}$")
        desc = fm["description"]
        self.assertTrue(20 <= len(desc) <= 1024, len(desc))
        self.assertNotRegex(desc, r"[<>]")          # rejected by skill validators
        self.assertIn("Use when", desc)

    def test_strict_yaml_rule_catches_a_bare_colon(self):
        with self.assertRaises(AssertionError):
            frontmatter("---\nname: x\ndescription: a: b\n---\n")
        self.assertEqual(frontmatter("---\nname: x\ndescription: 'a: b'\n---\n")["description"],
                         "a: b")


class TestNamesWhatExists(unittest.TestCase):
    def test_every_command_and_option_exists(self):
        """Each `oncemore <command> ...` in SKILL.md is a real subcommand and
        each --option on it is one of that subcommand's options."""
        cmds = subcommands()
        uses = re.findall(r"`oncemore ([a-z0-9-]+)([^`]*)`", skill())
        self.assertTrue(uses)
        for name, rest in uses:
            self.assertIn(name, cmds, f"SKILL.md names `oncemore {name}`, which does not exist")
            opts = {o for a in cmds[name]._actions for o in a.option_strings}
            for opt in re.findall(r"(?<![\w-])(--?[a-z][a-z-]*)", rest):
                self.assertIn(opt, opts, f"`oncemore {name}` has no option {opt}")

    def test_every_command_is_documented(self):
        documented = set(re.findall(r"`oncemore ([a-z0-9-]+)", skill()))
        self.assertEqual(set(subcommands()) - documented, set())
        for cmd, _ in contract.COMMANDS.values():
            self.assertIn(cmd, documented)

    def test_mcp_tools_match_the_server(self):
        text = skill()
        section = text.split("## MCP tools", 1)[1].split("\n## ", 1)[0]
        listed = set(re.findall(r"^\| `([a-z_]+)` \|", section, re.M))
        self.assertEqual(listed, set(Server(roots=[ROOT]).tools))

    def test_exit_codes_match_the_errors(self):
        from oncemore import errors
        text = skill()
        for cls in (errors.OncemoreError, errors.ProjectError, errors.MissingToolsError,
                    errors.ToolFailedError):
            self.assertIn(f"`{cls.exit_code}`", text)


class TestVerify(unittest.TestCase):
    """.claude/skills/verify/SKILL.md (DECISIONS §563): how a change is looked at on a disc before
    it is called done. What it tells to run exists as it stands there."""

    def setUp(self):
        with open(os.path.join(ROOT, ".claude", "skills", "verify", "SKILL.md"), encoding="utf-8") as f:
            self.text = f.read()

    def test_name_and_description(self):
        fm = frontmatter(self.text)
        self.assertEqual(set(fm), {"name", "description"})
        self.assertEqual(fm["name"], "verify")      # (its folder's name)
        self.assertTrue(20 <= len(fm["description"]) <= 1024, len(fm["description"]))
        self.assertNotRegex(fm["description"], r"[<>]")
        self.assertIn("Use when", fm["description"])

    def test_its_commands_and_options_exist(self):
        cmds = subcommands()
        uses = re.findall(r"^(\$E cli|\S+/bin/oncemore) ([a-z-]+)(.*)$", self.text, re.M)
        self.assertEqual([(who[-8:], name) for who, name, _ in uses],
                         [("$E cli", "build"), ("$E cli", "try"), ("oncemore", "build")])
        for _, name, rest in uses:
            opts = {o for a in cmds[name]._actions for o in a.option_strings}
            for opt in re.findall(r"(?<![\w-])(--?[a-z][a-z-]*)", rest):
                self.assertIn(opt, opts, f"`oncemore {name}` has no option {opt}")

    def test_both_discs_are_made_with_one_thread(self):
        """With more, two Blu-rays of one engine can differ where the rate is at its limit."""
        first = self.text.index(" cli build ")
        self.assertIn("export ONCEMORE_THREADS=1\n", self.text[:first])

    def test_its_files_exist(self):
        read = lambda *p: open(os.path.join(ROOT, *p), encoding="utf-8").read()
        # the engine it builds
        manifest = re.search(r"--manifest-path (\S+)", self.text).group(1)
        self.assertIn(f'name = "{re.search(r"target/release/(.+)", self.text).group(1)}"', read(*manifest.split("/")))
        # the sample it makes, and the screen it opens
        module, call, fmt = re.search(r"from tests import (\w+); \1\.make\('/tmp/v/sample', ('(\w+)', two=True)\)", self.text).groups()
        tree = ast.parse(read("tests", module + ".py"))
        make = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "make")
        self.assertEqual([a.arg for a in make.args.args], ["folder", "fmt", "two"], call)
        self.assertIn(fmt, cli.make_parser().parse_args(["build", "x", "-o", "y", "--format", fmt]).format)
        views = next(n.value for n in tree.body if isinstance(n, ast.Assign) and n.targets[0].id == "VIEWS")
        self.assertIn(re.search(r"/tmp/v/sample (\w+) <<", self.text).group(1), [k.value for k in views.keys])
        # the last release's engine, as its archive is packed
        archive = re.search(r"-p (oncemore-linux)-x86_64\.tar\.gz", self.text).group(1)
        packed = read("tools", "linux_package.sh")
        self.assertIn(f'"$OUT/{archive}-$ARCH.tar.gz"', packed)
        self.assertIn('"$WORK/oncemore/bin/oncemore"', packed)
        self.assertIn(f"dist/{archive}-*.tar.gz", read(".github", "workflows", "release.yml"))

    def test_its_script_can_be_read(self):
        script = re.search(r"<<'E'\n(.*?)^E$", self.text, re.S | re.M).group(1)
        compile(script, "SKILL.md", "exec")

if __name__ == "__main__":
    unittest.main()
