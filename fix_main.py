with open('src/patchfort/__main__.py') as f:
    content = f.read()
content = content.replace('            await mcp.run(transport="stdio")', '            mcp.run(transport="stdio")')
with open('src/patchfort/__main__.py', 'w') as f:
    f.write(content)
print('Done')
