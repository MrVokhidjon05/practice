''' FUNCTIONS
  (1) DEFINE vs CALL
  (2) Parameter vs Argument
  (3) Keyword & default arguments
  (4) Scope
'''

print("===== DEFINE (parameter) vs CALL (argument)  =====")
# build in function > print() type()
# Function - reusable block of code!
# Instead of block {} in JAVA, Python uses indentation!


# DEFINE - parameter
def greet(a):
    print(f"How do you do, {a}")


def greeting(b):
    print("greeting ishga tushdi")
    return f"Hi {b}"


# CALL - argument
result1 = greet('ALEX')
print("result1:", result1)

result2 = greeting("Kyle")
print("result2:", result2)


print("===== Keyword & default arguments =====")


# DEFINE
def give_greet(name, age=22):
    print("give_greet ishga tushdi")
    return f"Hi {name}, you are {age} years old!"


# CALL
result3 = give_greet(name="ALEX", age=21)
print("result3:", result3)

result4 = give_greet("Norton")
print("result4:", result4)


print("===== Scope =====")
b = 2129


def scope_test(a):
    c = a*b
    print(f"qiymat: {c}")


scope_test(100)
