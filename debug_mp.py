import mediapipe as mp
try:
    import mediapipe.python.solutions as solutions
    print("Success: import mediapipe.python.solutions")
    print(solutions.face_detection)
except ImportError as e:
    print(f"Failed: import mediapipe.python.solutions: {e}")

try:
    from mediapipe import solutions
    print("Success: from mediapipe import solutions")
except ImportError as e:
    print(f"Failed: from mediapipe import solutions: {e}")
