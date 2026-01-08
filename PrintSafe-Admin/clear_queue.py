import os

path = "jobqueue.pkl"
if os.path.exists(path):
    os.remove(path)
    print("✅ jobqueue.pkl cleared.")
else:
    print("⚠️ No jobqueue.pkl file found.")
