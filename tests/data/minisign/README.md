Fixtures made with the real `minisign` 0.11 and a throwaway **test** key
(its secret key was deleted; it signs nothing else):

    minisign -G -W -p test.pub -s test.key
    minisign -S -s test.key -m SHA256SUMS -t "GitMgr v9.9.9 SHA256SUMS"
    minisign -S -l -s test.key -m SHA256SUMS.legacy -t "legacy test"   # "Ed" (not prehashed)

They prove GitMgr's verifier reads minisign's own output. Not the release key.
