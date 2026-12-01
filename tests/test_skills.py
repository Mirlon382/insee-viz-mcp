"""What the server publishes under SEP-2640: three Agent Skills, and the doctrine at two addresses.

These go through `fastmcp.Client` with the Skills client extension registered -- what a host that
implements the extension does -- rather than calling the provider directly, so they prove the
capability negotiation, the manifest and the resource reads, not just the folder scan.

They loop over `SKILLS`: a fourth skill inherits every invariant for free, and a skill that stops
being served fails here instead of silently vanishing from the catalog.
"""

import hashlib
import re

import pytest
from fastmcp import Client
from fastmcp.skills.client import SkillsClientExtension
from mcp.shared.exceptions import MCPError
from mcp_types import INVALID_PARAMS

from insee_viz_mcp.resources.uris import GUIDE_URI, SKILL_URI

SKILLS = ("insee-figure", "insee-cartes", "insee-dossier")
DOCTRINE_URI = "skill://insee-figure/references/doctrine.md"
SKILLS_EXTENSION = "io.modelcontextprotocol/skills"

# A relative reference in a SKILL.md is resolved by the host against the skill's root.
REFERENCE = re.compile(r"`(references/[A-Za-z0-9_./-]+)`")
TOOL_MENTION = re.compile(r"\b(render_[a-z_]+)\b")


def skill_uri(name: str) -> str:
    return f"skill://{name}/SKILL.md"


def test_the_skill_uri_constant_matches_the_folder_the_provider_scans():
    # `SKILL_URI` is what the handshake and the prompt tell a model to load; a rename on one side
    # without the other would point every client at a 404 with a valid-looking URI.
    assert SKILL_URI == skill_uri(SKILLS[0])


async def test_the_skills_extension_is_declared_next_to_resources(server):
    async with Client(server, extensions=[SkillsClientExtension()]) as client:
        capabilities = client.server_capabilities

    # SEP-2640: a server declaring the extension MUST also declare the Resources capability,
    # because the skill files themselves are read through resources/read.
    assert capabilities.resources is not None
    assert SKILLS_EXTENSION in capabilities.extensions


async def test_every_skill_folder_is_served_with_its_whole_manifest(server):
    async with Client(server, extensions=[SkillsClientExtension()]) as client:
        skills = await client.list_skills()

    assert {str(skill.uri) for skill in skills} == {skill_uri(name) for name in SKILLS}
    for entry in skills:
        name = entry.frontmatter.root["name"]
        description = entry.frontmatter.root["description"]
        assert description and len(description) <= 1024
        uris = {str(resource.uri) for resource in entry.resources}
        assert skill_uri(name) in uris
        assert len(uris) == len(entry.resources), "a manifest cannot repeat a file"


async def test_every_served_file_matches_its_advertised_size_and_digest(server):
    async with Client(server, extensions=[SkillsClientExtension()]) as client:
        for entry in await client.list_skills():
            for resource in entry.resources:
                contents = await client.read_resource(str(resource.uri))
                payload = contents[0].text.encode("utf-8")
                assert len(payload) == resource.size, resource.uri
                assert resource.digest == "sha256:" + hashlib.sha256(payload).hexdigest()


async def test_every_skill_name_is_readable_off_its_uri(server):
    async with Client(server, extensions=[SkillsClientExtension()]) as client:
        skills = await client.list_skills()

    # The last segment of a skill's path must equal its frontmatter name, so the URI names the
    # skill without opening SKILL.md.
    for entry in skills:
        assert str(entry.uri).rsplit("/", 2)[-2] == entry.frontmatter.root["name"]


async def test_every_reference_named_in_a_skill_body_is_published(server):
    async with Client(server, extensions=[SkillsClientExtension()]) as client:
        for entry in await client.list_skills():
            name = entry.frontmatter.root["name"]
            body = (await client.read_resource(skill_uri(name)))[0].text
            published = {str(resource.uri) for resource in entry.resources}
            for path in sorted(set(REFERENCE.findall(body))):
                assert f"skill://{name}/{path}" in published, f"{name} names a missing {path}"


async def test_the_grammar_skill_points_at_its_doctrine(server):
    async with Client(server, extensions=[SkillsClientExtension()]) as client:
        body = (await client.read_resource(skill_uri("insee-figure")))[0].text

    assert "references/doctrine.md" in body


async def test_no_skill_names_a_tool_the_server_does_not_register(server):
    async with Client(server, extensions=[SkillsClientExtension()]) as client:
        tools = {tool.name for tool in await client.list_tools()}
        bodies = {}
        for entry in await client.list_skills():
            name = entry.frontmatter.root["name"]
            bodies[name] = (await client.read_resource(skill_uri(name)))[0].text

    for name, body in bodies.items():
        mentioned = set(TOOL_MENTION.findall(body))
        assert mentioned, f"{name} names no tool at all"
        assert mentioned <= tools, f"{name} names unregistered tools: {sorted(mentioned - tools)}"


async def test_the_doctrine_has_one_copy_and_two_addresses(server):
    async with Client(server, extensions=[SkillsClientExtension()]) as client:
        from_skill = (await client.read_resource(DOCTRINE_URI))[0].text
        from_resource = (await client.read_resource(GUIDE_URI))[0].text

    # A client without the extension reads the resource, a client with it reads the skill file;
    # both must serve the same bytes, or the two addresses drift.
    assert from_skill == from_resource
    assert "render_map" in from_skill and "Lecture" in from_skill


async def test_a_skill_is_fetchable_by_uri_and_an_unknown_one_is_invalid_params(server):
    async with Client(server, extensions=[SkillsClientExtension()]) as client:
        entry = await client.get_skill(skill_uri("insee-cartes"))
        with pytest.raises(MCPError) as caught:
            await client.get_skill(skill_uri("insee-map"))

    assert str(entry.uri) == skill_uri("insee-cartes")
    assert caught.value.code == INVALID_PARAMS
