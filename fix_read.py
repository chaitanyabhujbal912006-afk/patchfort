import re

with open('src/patchfort/tools/read.py') as f:
    content = f.read()

# Fix labels
content = content.replace(
    '        labels = [\n            {\n                "name": inline(label.get("name", ""), max_chars=100),',
    '        from .models import Label\n        labels = [\n            Label(\n                name=inline(label.get("name", ""), max_chars=100),')
content = content.replace(
    '                "color": label.get("color", ""),\n            }\n            for label in raw_labels',
    '                color=label.get("color", ""),\n            )\n            for label in raw_labels')

# Fix comments  
content = content.replace(
    '                comments_list.append(\n                    {\n                        "author": comment.get("user", {}).get("login", "unknown"),',
    '                from .models import Comment\n                comments_list.append(\n                    Comment(\n                        author=comment.get("user", {}).get("login", "unknown"),')
content = content.replace(
    '                        "body": comment_wrapped,\n                    }\n                )',
    '                        body=comment_wrapped,\n                    )\n                )')

# Fix files
content = content.replace(
    '        files = [\n            {\n                "filename": file["filename"],',
    '        from .models import PrFile\n        files = [\n            PrFile(\n                filename=file["filename"],')
content = content.replace(
    '                "changes": file.get("changes", 0),\n            }\n            for file in raw_files',
    '                changes=file.get("changes", 0),\n            )\n            for file in raw_files')

with open('src/patchfort/tools/read.py', 'w') as f:
    f.write(content)
print('Done')
