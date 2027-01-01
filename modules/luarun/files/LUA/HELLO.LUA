-- Try: lua LUA/HELLO.LUA Kraplia
local name = arg[1] or input("Your name: ") or "nobody"
print("Hello, " .. name .. "!")
for i, file in ipairs(files(".")) do
  print(i, file)
end
