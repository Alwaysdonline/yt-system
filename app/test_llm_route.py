import time
from ytsys.llm import ask, is_json_list

t = time.time()
text, used = ask("Return 5 tags for a space video as a JSON list and nothing else.", validate=is_json_list, max_tokens=120)
print("fast task ->", used, round(time.time() - t, 1), "s")
print(text)

t = time.time()
text, used = ask("A script says the video is 3 minutes long but lists 5 scenes of 90 seconds each. Is that consistent? Answer in one sentence.", kind="deep", max_tokens=600)
print("deep task ->", used, round(time.time() - t, 1), "s")
print(text)
