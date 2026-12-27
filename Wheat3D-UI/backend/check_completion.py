from services.completion import completion_status
import json
print(json.dumps(completion_status(), ensure_ascii=False, indent=2))
