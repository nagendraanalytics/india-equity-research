from ier.agents.claim_filter import is_false_benefit, clean_benefits


def test_negative_eps_in_brackets_is_not_a_benefit():
    assert is_false_benefit("Earnings per share were reported as (3.48) rupees.")


def test_negative_number_and_loss_words_are_not_benefits():
    assert is_false_benefit("Net profit was -12.5 crore for the year.")
    assert is_false_benefit("The company reported a net loss of 40 crore.")


def test_real_benefits_pass():
    assert not is_false_benefit("Revenue grew 18% year on year to 420 crore.")
    assert not is_false_benefit("Promoter holding is 56% with no pledging.")


def test_clean_benefits_drops_only_the_bad_ones():
    items = [{"text": "Earnings per share were (3.48) rupees."}, {"text": "Debt fell by 20%."}]
    assert clean_benefits(items) == [{"text": "Debt fell by 20%."}]


def test_year_ranges_are_not_flagged():
    assert not is_false_benefit("Margins improved over FY2023 - 2024 and 5–10% growth guided.")


def test_clean_benefits_accepts_plain_strings():
    assert clean_benefits(["Debt fell.", "Loss of 5 crore."]) == ["Debt fell."]
