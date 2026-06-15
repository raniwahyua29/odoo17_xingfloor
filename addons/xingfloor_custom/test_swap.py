import sys

def test_swap(borrower_seq, lender_seqs):
    lender_seqs_sorted = sorted(lender_seqs)
    vacated_seqs = list(lender_seqs_sorted)
    if borrower_seq:
        vacated_seqs.append(borrower_seq)
    else:
        vacated_seqs.append(10) # mock last+1
    
    vacated_seqs.sort()
    
    best_seq = vacated_seqs[0]
    remaining_seqs = vacated_seqs[1:]
    
    lender_seq_map = {lender_seqs_sorted[i]: remaining_seqs[i] for i in range(len(lender_seqs_sorted))}
    
    print(f"Borrower {borrower_seq} -> {best_seq}")
    for l in lender_seqs_sorted:
        print(f"Lender {l} -> {lender_seq_map[l]}")

print("Test 1: Borrower 3, Lenders 1, 2")
test_swap(3, [1, 2])

print("\nTest 2: Borrower 5, Lender 1")
test_swap(5, [1])

print("\nTest 3: Borrower None, Lender 1")
test_swap(None, [1])
