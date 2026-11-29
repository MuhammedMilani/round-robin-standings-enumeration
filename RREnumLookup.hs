{-# LANGUAGE BangPatterns #-}
{-# LANGUAGE DeriveGeneric #-}
{-# LANGUAGE OverloadedStrings #-}

-- Reference implementation of Algorithm 1 (Manuscript_Revised_final.docx).
-- Full: exact Algorithm 1 search. Ordering: same Full DFS with streaming
-- duplicate suppression and monotonicity check (submitted manuscript semantics).
-- Basic: omit D_r bounds and ordering (diagnostic; counts labelled row orders).
-- Counters describe search events; no unreported leaf prefilters are used.
module Main where

import qualified Data.List as L
import qualified Data.Map.Strict as M
import qualified Data.Set as S
import Data.Ord (comparing)
import Data.Array (Array, array, (!))
import Control.Monad (when)
import Control.Monad.State.Strict
import Data.Time.Clock (getCurrentTime, diffUTCTime)
import System.CPUTime (getCPUTime)
import System.Environment (getArgs)
import System.Exit (exitSuccess)
import System.IO (hSetBuffering, stdout, BufferMode(..), hSetEncoding, utf8)
import System.Directory (createDirectoryIfMissing)
import System.FilePath ((</>))
import Data.Aeson (ToJSON, encodeFile, object, (.=))
import GHC.Generics (Generic)

type WDL = (Int,Int,Int)
type Need = WDL
type Memo = M.Map [Need] Bool

data ConstraintSet = Basic | Ordering | Full | FullLookup deriving (Eq,Show,Read,Generic)
instance ToJSON ConstraintSet

-- The manuscript's (n,1,0) scoring, NOT conventional three-point scoring.
points :: Int -> WDL -> Int
points n (w,d,_) = n*w+d

rowKey :: Int -> WDL -> (Int,Int,Int,Int)
rowKey n x@(w,d,l) = (points n x,w,d,-l)

rowGE :: Int -> WDL -> WDL -> Bool
rowGE n a b = rowKey n a >= rowKey n b

sortDesc :: Int -> [WDL] -> [WDL]
sortDesc n = L.sortBy (flip (comparing (rowKey n)))

resultStates :: Int -> [WDL]
resultStates n = [(w,d,n-1-w-d) | w <- [0..n-1], d <- [0..n-1-w]]

scoreBounds :: Int -> Int -> (Int,Int)
scoreBounds n r = (n-r, (n*(2*n-r-1)) `div` 2)

domainAt :: Int -> Int -> [WDL]
domainAt n r =
  let (lo,hi) = scoreBounds n r
  in filter (\x -> let p = points n x in lo <= p && p <= hi)
            (sortDesc n (resultStates n))

-- All position domains are computed ONCE before the first Search call.
prepareDomains :: Int -> ConstraintSet -> Array Int [WDL]
prepareDomains n cs =
  let raw = sortDesc n (resultStates n)
  in array (1,n) [(r, if cs == Full || cs == FullLookup || cs == Ordering then domainAt n r else raw) | r <- [1..n]]

globalInvariantOK :: Int -> Int -> Int -> Bool
globalInvariantOK sw sd sl = sw == sl && even sd

-- Algorithm 1's precise lookahead AFTER placing row r.
lookaheadOK :: Int -> Int -> Int -> Int -> Bool
lookaheadOK n r sw sl = abs (sw-sl) <= (n-r)*(n-1)

-- Algorithm 2: exact residual WDL feasibility, memo local to each candidate.
-- Zero requirements are NOT filtered before checking the remaining-team count.
needsInvariantOK :: [Need] -> Bool
needsInvariantOK xs =
  sum [w | (w,_,_) <- xs] == sum [l | (_,_,l) <- xs]
  && even (sum [d | (_,d,_) <- xs])

validResidual :: [Need] -> Bool
validResidual xs =
  let k = length xs - 1
  in all (\(w,d,l) -> w >= 0 && d >= 0 && l >= 0 && w+d+l == k) xs

realizable :: Int -> [WDL] -> Bool
realizable n rows =
  length rows == n && fst (realizableMemo M.empty (sortDesc n rows))

realizableMemo :: Memo -> [Need] -> (Bool,Memo)
realizableMemo memo xs
  | null xs = (True,memo)
  | not (validResidual xs) || not (needsInvariantOK xs) = (False,memo)
  | otherwise =
      let st = L.sortBy (flip compare) xs
      in case M.lookup st memo of
           Just val -> (val,memo)
           Nothing ->
             let (val,memo1) = case st of
                   [] -> (True,memo)
                   (w,d,l):rest -> distribute memo w d l rest
                 memo2 = M.insert st val memo1
             in (val,memo2)

distribute :: Memo -> Int -> Int -> Int -> [Need] -> (Bool,Memo)
distribute memo w d l opps = assign memo w d l opps []
  where
    assign mem !w' !d' !l' [] acc =
      if w'==0 && d'==0 && l'==0
      then realizableMemo mem (reverse acc)
      else (False,mem)
    assign mem !w' !d' !l' ((ow,od,ol):rest) acc =
      try mem choices
      where
        choices =
          [ (w'>0 && ol>0, w'-1,d',l',(ow,od,ol-1))
          , (d'>0 && od>0, w',d'-1,l',(ow,od-1,ol))
          , (l'>0 && ow>0, w',d',l'-1,(ow-1,od,ol))
          ]
        try mem0 [] = (False,mem0)
        try mem0 ((False,_,_,_,_):ys) = try mem0 ys
        try mem0 ((True,nw,nd,nl,o):ys) =
          let (ans,mem1) = assign mem0 nw nd nl rest (o:acc)
          in if ans then (True,mem1) else try mem1 ys

data Counters = Counters
  { cNodes :: !Integer           -- calls to Search, including root
  , cPrOrder :: !Integer         -- attempted candidate extension fails order
  , cPrPart :: !Integer          -- attempted extension fails lookahead
  , cPrGlobal :: !Integer        -- completed candidate fails global invariants
  , cBTCalls :: !Integer         -- ACTUAL calls to Algorithm 2
  , cBTFalse :: !Integer        -- Algorithm 2 returns False
  , cBTTrue :: !Integer         -- Algorithm 2 returns True
  , cLeaves :: !Integer         -- complete candidates visited
  , cBoundExcluded :: !Integer  -- static D_r exclusions; NOT DFS events
  , cDuplicateCount :: !Integer -- Ordering-only discarded duplicate canonical standings
  , cLastScore :: !(Maybe [Int]) -- last accepted standing; Ordering-only streaming check
  } deriving (Show,Generic)
instance ToJSON Counters

zeroC :: Counters
zeroC = Counters 0 0 0 0 0 0 0 0 0 0 Nothing

incNode,incOrder,incPart,incGlobal,incBT,incBTFalse,incBTTrue,incLeaf :: State Counters ()
incNode = modify' (\c -> c{cNodes=cNodes c+1})
incOrder = modify' (\c -> c{cPrOrder=cPrOrder c+1})
incPart = modify' (\c -> c{cPrPart=cPrPart c+1})
incGlobal = modify' (\c -> c{cPrGlobal=cPrGlobal c+1})
incBT = modify' (\c -> c{cBTCalls=cBTCalls c+1})
incBTFalse = modify' (\c -> c{cBTFalse=cBTFalse c+1})
incBTTrue = modify' (\c -> c{cBTTrue=cBTTrue c+1})
incLeaf = modify' (\c -> c{cLeaves=cLeaves c+1})

-- Search matches Algorithm 1, including the root call and every guard.
-- Rather than storing S, it counts emitted canonical standings; the
-- injective row-to-score encoding and canonical ordering justify this.
search :: Int -> ConstraintSet -> Array Int [WDL] -> Int -> Maybe WDL
       -> Int -> Int -> Int -> [WDL] -> State Counters Integer
search n cs domains r prev !sw !sd !sl acc = do
  incNode
  if r == n+1
    then do
      incLeaf
      if not (globalInvariantOK sw sd sl)
        then incGlobal >> pure 0
        else do
          let rows = reverse acc
          incBT
          if realizable n rows
            then do
              incBTTrue
              if cs == Ordering
                then do
                  -- DFS emits rows in canonical descending key order. Because
                  -- points = n*w+d is injective for each feasible WDL row,
                  -- canonical score vectors have that same lexicographic order.
                  -- Hence duplicates, if present, must be adjacent and can be
                  -- detected without materializing the full answer set.
                  let scores = map (points n) rows
                  previous <- gets cLastScore
                  case previous of
                    Just old | old < scores -> error "Ordering: score-vector monotonicity violated"
                    Just old | old == scores -> do
                      modify' (\c -> c{cDuplicateCount=cDuplicateCount c+1})
                      pure 0
                    _ -> do
                      modify' (\c -> c{cLastScore=Just scores})
                      pure 1
                else pure 1
            else incBTFalse >> pure 0
    else loop (domains ! r)
  where
    loop [] = pure 0
    loop (x@(w,d,l):xs) = do
      allowed <- case prev of
        Nothing -> pure True
        Just p -> pure (cs == Basic || rowGE n p x)
      if not allowed
        then incOrder >> loop xs
        else do
          let sw' = sw+w
              sd' = sd+d
              sl' = sl+l
          if not (lookaheadOK n r sw' sl')
            then incPart >> loop xs
            else do
              a <- search n cs domains (r+1) (Just x) sw' sd' sl' (x:acc)
              b <- loop xs
              pure (a+b)

runEnumeration :: Int -> ConstraintSet -> (Integer,Counters)
runEnumeration n cs =
  let domains = prepareDomains n cs
      rawSize = toInteger (length (resultStates n))
      exclusions = if cs == Full || cs == FullLookup || cs == Ordering
          then sum [rawSize - toInteger (length (domains ! r)) | r <- [1..n]]
          else 0
      (answer,ct) = runState (search n cs domains 1 Nothing 0 0 0 []) zeroC
  in (answer,ct {cBoundExcluded = exclusions})

-- Enumerate all canonical score vectors for a smaller tournament.
-- This uses the original Full DFS and exact recursive feasibility test.
-- Unlike the count-only original, this materializes a Set for lookup.
collectCanon :: Int -> S.Set [Int]
collectCanon k
  | k == 1 = S.singleton [0]
  | k < 1 = error "collectCanon: k must be >= 1"
  | otherwise = S.fromList (walk 1 Nothing 0 0 0 [])
  where
    domains = prepareDomains k Full
    walk r prev sw sd sl acc
      | r == k+1 =
          if globalInvariantOK sw sd sl && realizable k (reverse acc)
          then [reverse (L.sort (map (points k) acc))]
          else []
      | otherwise =
          concatMap extension (domains ! r)
      where
        extension x@(w,d,l)
          | maybe False (\p -> not (rowGE k p x)) prev = []
          | not (lookaheadOK k r (sw+w) (sl+l)) = []
          | otherwise = walk (r+1) (Just x) (sw+w) (sd+d) (sl+l) (x:acc)

-- Independent exact predicate based on S_(n-1) membership.
-- Choose the first team and enumerate its outcomes against each opponent.
-- The remaining opponents must form a standing in the smaller tournament.
lookupRealizable :: Int -> S.Set [Int] -> [WDL] -> Bool
lookupRealizable n smaller rows
  | length rows /= n = False
  | n < 2 = False
  | otherwise =
      case rows of
        [] -> False
        ((w,d,l):opps) -> assign w d l opps []
  where
    assign w d l [] updated =
      w == 0 && d == 0 && l == 0 &&
      S.member (reverse (L.sort (map (points (n-1)) updated))) smaller
    assign w d l ((ow,od,ol):rest) updated =
         (w > 0 && ol > 0 && assign (w-1) d l rest ((ow,od,ol-1):updated))
      || (d > 0 && od > 0 && assign w (d-1) l rest ((ow,od-1,ol):updated))
      || (l > 0 && ow > 0 && assign w d (l-1) rest ((ow-1,od,ol):updated))

-- The SAME Full candidate generation and counters, replacing only the
-- realizability leaf predicate. This keeps the measured DFS identical.
searchWithLookup :: Int -> Array Int [WDL] -> S.Set [Int]
                 -> Int -> Maybe WDL -> Int -> Int -> Int -> [WDL]
                 -> State Counters Integer
searchWithLookup n domains smaller r prev !sw !sd !sl acc = do
  incNode
  if r == n+1
    then do
      incLeaf
      if not (globalInvariantOK sw sd sl)
        then incGlobal >> pure 0
        else do
          incBT
          if lookupRealizable n smaller (reverse acc)
            then incBTTrue >> pure 1
            else incBTFalse >> pure 0
    else loop (domains ! r)
  where
    loop [] = pure 0
    loop (x@(w,d,l):xs) = do
      let allowed = maybe True (\p -> rowGE n p x) prev
      if not allowed
        then incOrder >> loop xs
        else do
          let sw' = sw+w
              sd' = sd+d
              sl' = sl+l
          if not (lookaheadOK n r sw' sl')
            then incPart >> loop xs
            else do
              a <- searchWithLookup n domains smaller (r+1) (Just x)
                                    sw' sd' sl' (x:acc)
              b <- loop xs
              pure (a+b)

runLookup :: Int -> S.Set [Int] -> (Integer,Counters)
runLookup n smaller =
  let domains = prepareDomains n Full
      rawSize = toInteger (length (resultStates n))
      exclusions = sum [rawSize - toInteger (length (domains ! r)) | r <- [1..n]]
      (answer,ct) = runState
         (searchWithLookup n domains smaller 1 Nothing 0 0 0 []) zeroC
  in (answer, ct { cBoundExcluded = exclusions })

-- Reference brute-force oracle: use only for small n in tests.
-- It enumerates the actual 3^(n choose 2) labelled match outcomes.
referenceStandings :: Int -> [[Int]]
referenceStandings n = L.nub (L.sort (map toScores (allResults pairs)))
  where
    pairs = [(i,j) | i <- [0..n-1], j <- [i+1..n-1]]
    allResults [] = [replicate n (0,0,0)]
    allResults ((i,j):rest) =
      [update i j result rows | rows <- allResults rest, result <- [0::Int,1,2]]
    update i j result xs = zipWith alter [0..] xs
      where
        alter k (w,d,l)
          | k == i && result == 0 = (w+1,d,l)
          | k == j && result == 0 = (w,d,l+1)
          | (k == i || k == j) && result == 1 = (w,d+1,l)
          | k == i && result == 2 = (w,d,l+1)
          | k == j && result == 2 = (w+1,d,l)
          | otherwise = (w,d,l)
    toScores = reverse . L.sort . map (points n)

argument :: String -> String -> [String] -> String
argument key def args = case dropWhile (/= key) args of
  (_:value:_) -> value
  _ -> def

usage :: String
usage = unlines
  [ "Usage: rrenumlookup --n N [--mode Full|Ordering|Basic|FullLookup] [--out DIR] [--self-test]"
  , "Full: Algorithm 1; Ordering: identical Full DFS plus streaming duplicate check"
  , "Basic: reduced-constraint diagnostic; FullLookup: Full DFS, S_(n-1) leaf membership"
  , "--self-test: compare complete Full vs brute-force SETS for n=2..5"
  , "--export-standings --n N --out DIR: write complete canonical set for N<=7"
  , "--out: output directory for summary JSON/CSV"
  , "This reference executable is sequential; no parallel speedup is claimed."
  ]

main :: IO ()
main = do
  hSetBuffering stdout LineBuffering
  hSetEncoding stdout utf8
  args <- getArgs
  when ("--help" `elem` args) $ putStrLn usage >> exitSuccess
  when ("--export-standings" `elem` args) $ do
    let nExport = read (argument "--n" "5" args) :: Int
        outExport = argument "--out" "export_standings" args
    when (nExport < 2 || nExport > 7) $ error "Export range is n=2..7"
    createDirectoryIfMissing True outExport
    let canonicalSet = collectCanon nExport
        header = L.intercalate "," ["rank_"++show k | k <- [1..nExport]]
        csv = unlines (header : map (L.intercalate "," . map show) (S.toDescList canonicalSet))
        path = outExport </> ("standings_n"++show nExport++".csv")
    writeFile path csv
    putStrLn ("Exported canonical standings: "++show (S.size canonicalSet)++" to "++path)
    exitSuccess
  when ("--self-test" `elem` args) $ do
    mapM_ (\n -> do
      let (cnt,_) = runEnumeration n Full
          bruteSet = S.fromList (referenceStandings n)
          algSet = collectCanon n
          ref = toInteger (S.size bruteSet)
      putStrLn ("n="++show n++" algorithm1="++show cnt++" brute-force="++show ref
           ++" equalCompleteSets="++show (algSet == bruteSet))
      when (cnt /= ref || algSet /= bruteSet) (error ("Validation failed at n="++show n))
      ) [2..5]
    mapM_ (\k -> do
      let smaller = collectCanon (k-1)
          (lookupCount, lookupCt) = runLookup k smaller
          (baseCount, baseCt) = runEnumeration k Full
          reference = toInteger (length (referenceStandings k))
          sameNodes = cNodes lookupCt == cNodes baseCt
          sameBT = cBTCalls lookupCt == cBTCalls baseCt
      putStrLn ("LOOKUP n="++show k++" count="++show lookupCount
             ++" full="++show baseCount++" brute="++show reference
             ++" sameNodes="++show sameNodes++" sameBT="++show sameBT)
      when (lookupCount /= baseCount || lookupCount /= reference
            || not sameNodes || not sameBT)
        (error ("Lookup self-test failed at n="++show k))
      ) [2..5]
    mapM_ (\k -> do
      let (fullCount, fullC) = runEnumeration k Full
          (ordCount, ordC) = runEnumeration k Ordering
      putStrLn ("ORDERING n="++show k++" count="++show ordCount
             ++" full="++show fullCount
             ++" sameNodes="++show (cNodes ordC == cNodes fullC)
             ++" duplicateCount="++show (cDuplicateCount ordC))
      when (ordCount /= fullCount || cNodes ordC /= cNodes fullC
            || cBTCalls ordC /= cBTCalls fullC || cDuplicateCount ordC /= 0)
        (error ("Ordering validation failed at n="++show k))
      ) [2..5]
    putStrLn "All self-tests passed."
    exitSuccess
  let n = read (argument "--n" "7" args) :: Int
      mode = read (argument "--mode" "Full" args) :: ConstraintSet
      out = argument "--out" ("output_n" ++ show n) args
  when (n < 2) $ error "n must be >= 2"
  createDirectoryIfMissing True out
  -- Precompute S_(n-1) OUTSIDE the timed candidate search, but measure
  -- precomputation separately. Both timings are saved for fair comparison.
  preWall0 <- getCurrentTime
  preCpu0 <- getCPUTime
  let smaller = if mode == FullLookup then collectCanon (n-1) else S.empty
  when (mode == FullLookup) $ S.size smaller `seq` pure ()
  preWall1 <- getCurrentTime
  preCpu1 <- getCPUTime
  wall0 <- getCurrentTime
  cpu0 <- getCPUTime
  let (valid,counters) = if mode == FullLookup
                         then runLookup n smaller
                         else runEnumeration n mode
  putStrLn ("Valid count: "++show valid)
  putStrLn ("Counters: "++show counters)
  valid `seq` counters `seq` pure ()
  wall1 <- getCurrentTime
  cpu1 <- getCPUTime
  let wallSeconds = realToFrac (diffUTCTime wall1 wall0) :: Double
      cpuSeconds = fromIntegral (cpu1-cpu0) / 1e12 :: Double
      preWallSeconds = if mode == FullLookup
        then realToFrac (diffUTCTime preWall1 preWall0) :: Double else 0
      preCpuSeconds = if mode == FullLookup
        then fromIntegral (preCpu1-preCpu0) / 1e12 :: Double else 0
      preCount = if mode == FullLookup then S.size smaller else 0
      path = out </> ("result_" ++ show n ++ "_" ++ show mode ++ ".json")
  encodeFile path $ object
    [ "n" .= n, "mode" .= mode, "valid_tables" .= valid
    , "wall_seconds" .= wallSeconds, "cpu_seconds" .= cpuSeconds
    , "precompute_wall_seconds" .= preWallSeconds
    , "precompute_cpu_seconds" .= preCpuSeconds
    , "precompute_standing_count" .= preCount
    , "total_wall_seconds" .= (wallSeconds + preWallSeconds)
    , "total_cpu_seconds" .= (cpuSeconds + preCpuSeconds)
    , "counters" .= counters
    , "implementation" .= ("Full candidate DFS with S_(n-1) membership realizability variant" :: String)
    ]
  appendFile (out </> "summary.csv") $ concat
    [show n,",",show mode,",",show valid,",",show wallSeconds,",",show cpuSeconds,
     ",",show preWallSeconds,",",show preCpuSeconds,"\n"]
  putStrLn ("Lookup set size: " ++ show preCount)
  putStrLn ("Precompute wall seconds: " ++ show preWallSeconds)
  putStrLn ("Candidate-search wall seconds: " ++ show wallSeconds)
  putStrLn ("Output: " ++ path)
