with open('src/patchfort/tools/read.py') as f:
    content = f.read()

old1 = '''                        "created_at": comment.get("created_at", ""),'''
new1 = '''                        created_at=comment.get("created_at", ""),'''
content = content.replace(old1, new1)

old2 = '''                "status": file.get("status", ""),'''
new2 = '''                status=file.get("status", ""),'''
content = content.replace(old2, new2)

old3 = '''                "additions": file.get("additions", 0),'''
new3 = '''                additions=file.get("additions", 0),'''
content = content.replace(old3, new3)

old4 = '''                "deletions": file.get("deletions", 0),'''
new4 = '''                deletions=file.get("deletions", 0),'''
content = content.replace(old4, new4)

with open('src/patchfort/tools/read.py', 'w') as f:
    f.write(content)
print('Done')
