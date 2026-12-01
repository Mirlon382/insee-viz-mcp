"""What the server publishes under SEP-2640: one Agent Skill, and the doctrine at two addresses.

These go through `fastmcp.Client` with the Skills client extension registered -- what a host that
implements the extension does -- rather than calling the provider directly, so they prove the
capability negotiation, the manifest and the resource reads, not just the folder scan.
"""

import hashlib
import re

import pytest
from fastmcp import Client
from fastmcp.skills.client import SkillsClientExtension
from mcp.shared.exceptions import MCPError
from mcp_types import INVALID_PARAMS

from insee_viz_mcp.resources.uris import GUIDE_URI

SKILL_URI = "skill://insee-figure/SKILL.md"
DOCTRINE_URI = "skill://insee-figure/references/doctrine.md"
SKILLS_EXTENSION = "io.modelcontextprotocol/skills"

# A relative reference in a SKILL.md is resolved by the host against the skill's root.
REFERENCE = re.compile(r"`(references/[A-Za-z0-9_./-]+)`")
TOOL_MENTION = re.compile(r"\b(render_[a-z_]+|recommend_chart)\b")


async def test_the_skills_extension_is_declared_next_to_resources(server):
    async with Client(server, extensions=[SkillsClientExtension()]) as client:
        capabilities = client.server_capabilities

    # SEP-2640: a server declaring the extension MUST also declare the Resources capability,
    # because the skill files themselves are read through resources/read.
    assert capabilities.resources is not None
    assert SKILLS_EXTENSION in capabilities.extensions


async def test_the_doctrine_is_listed_as_a_skill_with_its_whole_manifest(server):
    async with Client(server, extensions=[SkillsClientExtension()]) as client:
        skills = await client.list_skills()

    assert [str(skill.uri) for skill in skills] == [SKILL_URI]
    entry = skills[0]
    assert entry.frontmatter.root["name"] == "insee-figure"
    assert entry.frontmatter.root["description"]
    assert len(entry.frontmatter.root["description"]) <= 1024
    assert {str(resource.uri) for resource in entry.resources} == {SKILL_URI, DOCTRINE_URI}


async def test_every_served_file_matches_its_advertised_size_and_digest(server):
    async with Client(server, extensions=[SkillsClientExtension()]) as client:
        entry = (await client.list_skills())[0]
        for resource in entry.resources:
            contents = await client.read_resource(str(resource.uri))
            payload = contents[0].text.encode("utf-8")
            assert len(payload) == resource.size, resource.uri
            assert resource.digest == "sha256:" + hashlib.sha256(payload).hexdigest()


async def test_the_skill_name_is_readable_off_its_uri(server):
    async with Client(server, extensions=[SkillsClientExtension()]) as client:
        entry = (await client.list_skills())[0]

    # The last segment of the skill path must equal the frontmatter name, so `skill://insee-figure`
    # identifies the skill without opening SKILL.md.
    assert str(entry.uri).rsplit("/", 2)[-2] == entry.frontmatter.root["name"]


async def test_every_reference_named_in_the_skill_body_is_published(server):
    async with Client(server, extensions=[SkillsClientExtension()]) as client:
        body = (await client.read_resource(SKILL_URI))[0].text
        published = {str(resource.uri) for resource in (await client.list_skills())[0].resources}

    named = set(REFERENCE.findall(body))
    assert named, "the skill must point at its reference file"
    for path in sorted(named):
        assert f"skill://insee-figure/{path}" in published


async def test_the_skill_only_names_tools_the_server_registers(server):
    async with Client(server, extensions=[SkillsClientExtension()]) as client:
        tools = {tool.name for tool in await client.list_tools()}
        body = (await client.read_resource(SKILL_URI))[0].text

    mentioned = set(TOOL_MENTION.findall(body))
    assert "recommend_chart" in mentioned
    assert mentioned <= tools, f"skill names unregistered tools: {sorted(mentioned - tools)}"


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
        entry = await client.get_skill(SKILL_URI)
        with pytest.raises(MCPError) as caught:
            await client.get_skill("skill://insee-cartes/SKILL.md")

    assert str(entry.uri) == SKILL_URI
    assert caught.value.code == INVALID_PARAMS
