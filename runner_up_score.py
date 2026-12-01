if __name__ == '__main__':
    n = int(input())
    arr = map(int, input().split())
    # scores = list(map(int, input().split()))
    
    highest = max(arr)
    runner_up = max([s for s in arr if s ! highest])
    print(runner_up)
