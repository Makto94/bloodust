-- Pipelining depth in args[1] (16 for plaintext, as TechEmpower) and one machine-readable line.
init = function(args)
  local r = {}
  for i = 1, tonumber(args[1]) or 1 do r[i] = wrk.format() end
  req = table.concat(r)
end
request = function() return req end
done = function(s, l)
  local e = s.errors.connect + s.errors.read + s.errors.write + s.errors.status + s.errors.timeout
  io.write(string.format("CSV %d %d %d %d %d\n", s.requests, s.duration, l:percentile(50), l:percentile(99), e))
end
