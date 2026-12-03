with open('src/patchfort/tools/read.py') as f:
    content = f.read()

old = '''                "description": inline(label.get("description", ""), max_chars=200)
                if label.get("description")
                else None,'''
new = '''                description=inline(label.get("description", ""), max_chars=200)
                if label.get("description")
                else None,'''

content = content.replace(old, new)

with open('src/patchfort/tools/read.py', 'w') as f:
    f.write(content)
print('Done')
