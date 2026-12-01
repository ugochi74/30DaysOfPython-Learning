# if __name__ == '__main__':
#     n = int(input())
#     arr = list(map(int, input().split()))
#     # scores = list(map(int, input().split()))
    
#     highest = max(arr)
#     runner_up = max([s for s in arr if s != highest])
#     print(runner_up)
students = [
    ['Harry', 37.21],
    ['Berry', 37.21],
    ['Tina', 37.2],
    ['Akriti', 41.0],
    ['Harsh', 39.0]
]

unique_grades = sorted(set([grade for name, grade in students]))
second_lowest = unique_grades[1]  # <-- Make sure [1] is here!
runner_up_students = sorted([name for name, grade in students if grade == second_lowest])

for name in runner_up_students:
    print(name)
