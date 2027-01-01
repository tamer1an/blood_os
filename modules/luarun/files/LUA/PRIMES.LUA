-- Try: lua LUA/PRIMES.LUA 100
local last = tonumber(arg[1]) or 50
local started, found = clock(), {}
for n = 2, last do
  local prime = true
  for d = 2, math.floor(math.sqrt(n)) do
    if n % d == 0 then prime = false break end
  end
  if prime then found[#found + 1] = n end
end
write("PRIMES.TXT", table.concat(found, " ") .. "\n")
print(#found .. " primes up to " .. last .. " are in PRIMES.TXT")
print(string.format("%.2f s", clock() - started))
