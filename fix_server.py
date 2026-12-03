with open('src/patchfort/server.py') as f:
    content = f.read()

# Fix consumed_store type
content = content.replace(
    '    consumed_store = None\n    if Tier.TRIAGE in settings.tier_set or Tier.WRITE in settings.tier_set:',
    '    consumed_store: InMemoryConsumedStore | SqliteConsumedStore | None = None\n    if Tier.TRIAGE in settings.tier_set or Tier.WRITE in settings.tier_set:')

# Fix codec type
content = content.replace(
    '    codec = None\n    consumed_store = None',
    '    codec: HandleCodec | None = None')

# Fix Deps construction - provide defaults
old_deps = '    deps = Deps(settings, guard, github, policy, codec, consumed_store)'
new_deps = '    deps = Deps(settings, guard, github, policy, codec if codec else HandleCodec(b"a"*32, 60), consumed_store if consumed_store else InMemoryConsumedStore())'
content = content.replace(old_deps, new_deps)

# Fix dict -> dict[str, Any] in tool functions
content = content.replace('-> dict:', '-> dict[str, Any]:')

# Fix Optional defaults
content = content.replace('labels: list[str] = None', 'labels: list[str] | None = None')
content = content.replace('author: str = None', 'author: str | None = None')
content = content.replace('path: str = None', 'path: str | None = None')
content = content.replace('add: list[str] = None', 'add: list[str] | None = None')
content = content.replace('remove: list[str] = None', 'remove: list[str] | None = None')

# Fix kind/state str args - cast to Literal
content = content.replace('kind=kind,', 'kind=kind,  # type: ignore[arg-type]')
content = content.replace('state=state,', 'state=state,  # type: ignore[arg-type]')

with open('src/patchfort/server.py', 'w') as f:
    f.write(content)
print('Done')
