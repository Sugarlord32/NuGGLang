"""Interpreter tests for built-in functions, methods, indexing and slicing."""

from __future__ import annotations

import json
import os
import tempfile
import unittest

from tests.helpers import run, run_error


class OutputAndInputTests(unittest.TestCase):
    def test_puts_variants(self):
        out, _ = run("""
puts "a"
puts 1, 2
puts [1, 2, [3, 4]]
puts nil
puts true
puts()
puts :sym
""")
        self.assertEqual(out, "a\n1\n2\n1\n2\n[3, 4]\n\ntrue\n\nsym\n")

    def test_puts_returns_nil_and_p_returns_value(self):
        out, _ = run("""
puts puts("x") == nil
p 5
p "s"
p [1, 2]
p nil
""")
        self.assertEqual(out, "x\ntrue\n5\n\"s\"\n[1, 2]\nnil\n")

    def test_p_multiple_args_returns_list_of_args(self):
        out, _ = run("""
x = p 1, 2
p x
""")
        self.assertEqual(out, "1\n2\n[1, 2]\n")

    def test_print_joins_with_spaces_and_newline(self):
        out, _ = run('print "a", 1, true\nprint "b"\n')
        self.assertEqual(out, "a 1 true\nb\n")

    def test_input_reads_lines(self):
        out, _ = run("""
a = input()
b = input("prompt: ")
puts a
puts b == nil
""", stdin="hello\n")
        self.assertEqual(out, "prompt: hello\ntrue\n")

    def test_input_strips_newline(self):
        out, _ = run('puts "[" + input() + "]"\n', stdin="line\n")
        self.assertEqual(out, "[line]\n")


class CoreBuiltinTests(unittest.TestCase):
    def test_len(self):
        out, _ = run("""
puts len("abc")
puts len([1, 2])
puts len({"a" => 1})
puts len(1..4)
puts len(1...4)
""")
        self.assertEqual(out, "3\n2\n1\n4\n3\n")
        for src in ("len(1)\n", "len(nil)\n"):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, "TypeError")

    def test_type(self):
        out, _ = run("""
puts type(1)
puts type(1.5)
puts type("s")
puts type(true)
puts type([1])
puts type({"a" => 1})
puts type(:s)
puts type(1..2)
puts type(nil)
puts type(puts)
puts type(len)
""")
        self.assertEqual(out, (
            "int\nfloat\nstr\nbool\nlist\ndict\nsymbol\nrange\nnil\n"
            "function\nfunction\n"
        ))

    def test_conversions(self):
        out, _ = run("""
puts int("42")
puts int(" 42 ")
puts int("0x10")
puts int("0b101")
puts int(3.9)
puts int(-3.9)
puts int(true)
puts int(false)
puts float("3.5")
puts float(2)
puts float("  2e2 ")
puts str(42)
puts str(1.5)
puts str(true)
puts str(nil)
puts str(:sym)
puts bool(0)
puts bool("")
puts bool(nil)
puts bool(false)
puts bool(true)
""")
        self.assertEqual(out, (
            "42\n42\n16\n5\n3\n-3\n1\n0\n3.5\n2.0\n200.0\n42\n1.5\n"
            "true\n\nsym\ntrue\ntrue\nfalse\nfalse\ntrue\n"
        ))

    def test_int_with_base(self):
        out, _ = run("""
puts int("ff", 16)
puts int("1010", 2)
puts int("17", 8)
""")
        self.assertEqual(out, "255\n10\n15\n")

    def test_conversion_errors(self):
        for src, expected in (
            ('int("abc")\n', "CoercionError"),
            ("int(nil)\n", "CoercionError"),
            ("int([])\n", "CoercionError"),
            ("float(\"x\")\n", "CoercionError"),
            ('int("12", 2)\n', "ValueError"),
            ("int(1, 10)\n", "TypeError"),
            ("int()\n", "ArgumentError"),
        ):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, expected)

    def test_symbol_builtin(self):
        out, _ = run("""
s = symbol("abc")
puts s
puts type(s)
puts symbol(:existing) == :existing
puts s == :abc
puts "abc".to_sym == s
""")
        self.assertEqual(out, "abc\nsymbol\ntrue\ntrue\ntrue\n")
        err = run_error("symbol(5)\n")
        self.assertEqual(err.type_name, "TypeError")

    def test_list_helpers_append_pop_remove(self):
        out, _ = run("""
lst = [1, 2, 3]
r = append(lst, 4)
puts r == lst
puts lst
puts pop(lst)
puts lst
puts pop(lst, 0)
puts lst
puts remove(lst, 2)
puts lst
""")
        self.assertEqual(out, "true\n1\n2\n3\n4\n4\n1\n2\n3\n1\n2\n3\n2\n3\n")

    def test_list_helper_errors(self):
        for src, expected in (
            ("pop([])\n", "IndexError"),
            ("pop([1], 5)\n", "IndexError"),
            ("remove([1], 9)\n", "ValueError"),
            ("append(1, 2)\n", "TypeError"),
            ("pop(1)\n", "TypeError"),
            ("remove(1, 2)\n", "TypeError"),
        ):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, expected)

    def test_abs_min_max_sum(self):
        out, _ = run("""
puts abs(-5)
puts abs(2.5)
puts min(3, 1, 2)
puts max(3, 1, 2)
puts min([4, 2, 9])
puts max([4, 2, 9])
puts min([2.5, 2])
puts sum([1, 2, 3])
puts sum(1..4)
puts sum([])
puts sum(5, 3)
puts sum(1, 2, 3, 4)
""")
        self.assertEqual(out, "5\n2.5\n1\n3\n2\n9\n2\n6\n10\n0\n8\n10\n")

    def test_min_max_sum_errors(self):
        for src, expected in (
            ("min([])\n", "ValueError"),
            ("max([])\n", "ValueError"),
            ("sum(5)\n", "TypeError"),
            ('abs("x")\n', "TypeError"),
            ("sum()\n", "ArgumentError"),
        ):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, expected)

    def test_sorted(self):
        out, _ = run("""
puts sorted([3, 1, 2])
puts sorted(["b", "a"])
puts sorted(3..1)
def neg(x)
  -x
end
puts sorted([1, 3, 2], neg)
puts sorted(["aa", "b", "ccc"], len)
""")
        self.assertEqual(out, "1\n2\n3\na\nb\n1\n2\n3\n3\n2\n1\nb\naa\nccc\n")

    def test_sorted_does_not_mutate(self):
        out, _ = run("""
x = [3, 1, 2]
y = sorted(x)
puts x
puts y
""")
        self.assertEqual(out, "3\n1\n2\n1\n2\n3\n")

    def test_sorted_errors(self):
        for src, expected in (
            ("sorted(5)\n", "TypeError"),
            ("sorted([1], 5)\n", "TypeError"),
            ("sorted(1, 2, 3)\n", "ArgumentError"),
        ):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, expected)

    def test_range_builtin(self):
        out, _ = run("""
p range(4)
p range(1, 4)
p range(1, 8, 2)
p range(3, 0, -1)
p range(0)
""")
        self.assertEqual(out, (
            "[0, 1, 2, 3]\n[1, 2, 3]\n[1, 3, 5, 7]\n[3, 2, 1]\n[]\n"
        ))
        for src, expected in (
            ("range(1, 2, 0)\n", "ValueError"),
            ("range()\n", "ArgumentError"),
            ('range("a")\n', "TypeError"),
        ):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, expected)

    def test_file_read_write(self):
        with tempfile.TemporaryDirectory(dir="/tmp/opencode") as td:
            path = os.path.join(td, "data.txt")
            p = json.dumps(path)
            out, _ = run(f"""
write_file({p}, "line1\\nline2\\n")
puts read_file({p})
""")
            self.assertEqual(out, "line1\nline2\n\n")
            out, _ = run(f"write_file({p}, \"replaced\")\nputs read_file({p})\n")
            self.assertEqual(out, "replaced\n")
            err = run_error(f'read_file({json.dumps(path + ".missing")})\n')
            self.assertEqual(err.type_name, "IOError")
            err = run_error(f'write_file({p}, 1)\n')
            self.assertEqual(err.type_name, "TypeError")


class StringMethodTests(unittest.TestCase):
    def test_basic_string_methods(self):
        out, _ = run("""
puts "abc".length
puts "abc".size
puts "".empty?
puts "abc".upper
puts "abc".upcase
puts "ABC".lower
puts "ABC".downcase
puts "hello world".capitalize
puts "  x  ".strip
puts "  x  ".trim
puts "  x".lstrip + "|"
puts "x  ".rstrip + "|"
puts "abc".reverse
puts "abc".chars
puts "a,b,c".split(",")
puts "a b  c".split
puts "a-b-c".split("-", 1) if false
""")
        self.assertEqual(out, (
            "3\n3\ntrue\nABC\nABC\nabc\nabc\nHello world\nx\nx\nx|\nx|\n"
            "cba\na\nb\nc\na\nb\nc\na\nb\nc\n"
        ))

    def test_split_modes(self):
        out, _ = run("""
p "a,b,c".split(",")
p "a b  c".split
""")
        self.assertEqual(out, '["a", "b", "c"]\n["a", "b", "c"]\n')
        err = run_error('"abc".split("")\n')
        # Empty separator is rejected.
        self.assertEqual(err.type_name, "ValueError")

    def test_string_predicates_and_search(self):
        out, _ = run("""
puts "hello".include?("ell")
puts "hello".include?("xyz")
puts "hello".startswith("he")
puts "hello".start_with?("he")
puts "hello".endswith("lo")
puts "hello".end_with?("lo")
puts "hello".index("l")
puts "hello".index("z") == nil
puts "hello".replace("l", "x")
""")
        self.assertEqual(out, "true\nfalse\ntrue\ntrue\ntrue\ntrue\n2\ntrue\nhexxo\n")

    def test_string_conversions(self):
        out, _ = run("""
puts "42".to_int
puts "  0x10 ".to_int
puts "-3".to_i
puts "3.5".to_float
puts "2".to_f
puts "A".ord
""")
        self.assertEqual(out, "42\n16\n-3\n3.5\n2.0\n65\n")
        for src, expected in (
            ('"abc".to_int\n', "ValueError"),
            ('"abc".to_float\n', "ValueError"),
            ('"ab".ord\n', "ValueError"),
        ):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, expected)

    def test_string_indexing_and_slicing(self):
        out, _ = run("""
s = "abcdef"
puts s[0]
puts s[-1]
puts s[1..3]
puts s[1...3]
puts s[4..2]
puts s.slice(2)
puts s.slice(2, 3)
puts s[0..0]
puts s[10..20] == ""
puts s[-2..-1]
""")
        self.assertEqual(out, (
            "a\nf\nbcd\nbc\n\nc\ncde\na\ntrue\nef\n"
        ))

    def test_string_index_errors(self):
        for src, expected in (
            ('s = "abc"\ns[5]\n', "IndexError"),
            ('s = "abcdef"\ns[0] = "x"\n', "TypeError"),
            ('"abc"["a"]\n', "TypeError"),
        ):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, expected)

    def test_string_immutability_and_index_reference(self):
        out, _ = run('s = "abc"\nr = &s[0]\nputs r.value\nputs r.immutable?\n')
        self.assertEqual(out, "a\ntrue\n")
        err = run_error('s = "abc"\nr = &mut s[0]\n')
        self.assertEqual(err.type_name, "TypeError")
        self.assertIn("immutable", err.message)


class ListMethodTests(unittest.TestCase):
    def test_mutation_methods(self):
        out, _ = run("""
a = [1, 2, 3]
r = a.push(4)
puts r == a
puts a
a.push(5, 6)
puts a.length
puts a.pop
puts a
puts a.pop(0)
puts a
a.unshift(0)
puts a
a.insert(2, 99)
puts a
puts a.remove(99)
puts a
puts a.delete_at(0)
puts a
a.concat([7, 8])
puts a
a.clear
puts a
puts a.empty?
""")
        self.assertEqual(out, (
            "true\n1\n2\n3\n4\n6\n6\n1\n2\n3\n4\n5\n1\n2\n3\n4\n5\n"
            "0\n2\n3\n4\n5\n0\n2\n99\n3\n4\n5\n99\n0\n2\n3\n4\n5\n"
            "0\n2\n3\n4\n5\n2\n3\n4\n5\n7\n8\ntrue\n"
        ))

    def test_shift_and_negative_pop(self):
        out, _ = run("""
a = [1, 2, 3]
puts a.shift
puts a
puts a.pop
puts a
puts a.pop
puts a
begin
  a.pop
rescue IndexError => e
  puts e.message
end
puts a.shift == nil
""")
        self.assertEqual(out, "1\n2\n3\n3\n2\n2\npop from empty list\ntrue\n")

    def test_query_and_order_methods(self):
        out, _ = run("""
a = [3, 1, 2]
puts a.length
puts a.size
puts a.empty?
puts a.include?(2)
puts a.include?(9)
puts a.index(1)
puts a.index(99) == nil
puts a.first
puts a.last
puts [].first == nil
puts [].last == nil
puts a.count
puts [1, 2, 1, 1].count(1)
puts a.reverse
puts a
puts a.sort
puts a
puts a.sum
puts a.min
puts a.max
puts a.join("-")
puts [].sum
puts [].join(",") == ""
""")
        self.assertEqual(out, (
            "3\n3\nfalse\ntrue\nfalse\n1\ntrue\n3\n2\ntrue\ntrue\n3\n3\n"
            "2\n1\n3\n3\n1\n2\n1\n2\n3\n3\n1\n2\n6\n1\n3\n3-1-2\n0\ntrue\n"
        ))

    def test_sort_bang_and_reverse_bang(self):
        out, _ = run("""
a = [3, 1, 2]
r = a.sort!
puts r == a
puts a
b = ["bb", "a", "ccc"]
def key(x)
  x.length
end
b.sort!(key)
puts b
c = [1, 2, 3]
c.reverse!
puts c
""")
        self.assertEqual(out, "true\n1\n2\n3\na\nbb\nccc\n3\n2\n1\n")

    def test_dup_and_copy(self):
        out, _ = run("""
a = [1, 2]
b = a.dup
b.push(3)
puts a
puts b
c = a.copy
puts c
""")
        self.assertEqual(out, "1\n2\n1\n2\n3\n1\n2\n")

    def test_functional_methods(self):
        out, _ = run("""
def double(x)
  x * 2
end
def even(x)
  x % 2 == 0
end
def add(a, b)
  a + b
end
a = [1, 2, 3, 4]
puts a.map(double)
puts a.collect(double)
puts a.filter(even)
puts a.select(even)
puts a.reject(even)
puts a.reduce(add)
puts a.reduce(10, add)
puts a.inject(add)
puts [].reduce(add) == nil
puts a.any?(even)
puts [1, 3].any?(even)
puts a.all?(even)
puts [2, 4].all?(even)
puts [1, 2, 0].any?
puts [1, 2, 3].all?
puts [].any?
puts [].all?
""")
        self.assertEqual(out, (
            "2\n4\n6\n8\n2\n4\n6\n8\n2\n4\n2\n4\n1\n3\n10\n20\n10\ntrue\n"
            "true\nfalse\nfalse\ntrue\ntrue\ntrue\nfalse\ntrue\n"
        ))

    def test_each_and_snapshot_iteration(self):
        out, _ = run("""
def show(x)
  puts x
end
a = [1, 2, 3]
r = a.each(show)
puts r == a
total = 0
def accum(x)
  total += x
end
a.each(accum)
puts total
""")
        self.assertEqual(out, "1\n2\n3\ntrue\n6\n")

    def test_list_method_errors(self):
        for src, expected in (
            ("[1].map(5)\n", "TypeError"),
            ("[].map()\n", "ArgumentError"),
            ('[1].join(1)\n', "TypeError"),
            ("[1, 2].sort(5)\n", "TypeError"),
            ("[1].insert(0)\n", "ArgumentError"),
        ):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, expected)

    def test_list_indexing_and_slicing(self):
        out, _ = run("""
a = [10, 20, 30, 40]
puts a[0]
puts a[-1]
puts a[-4]
p a[1..2]
p a[1...2]
p a[2..1]
p a.slice(1)
p a.slice(1, 2)
p a[1..3]
""")
        self.assertEqual(out, (
            "10\n40\n10\n[20, 30]\n[20]\n[]\n20\n[20, 30]\n[20, 30, 40]\n"
        ))

    def test_list_index_assignment(self):
        out, _ = run("""
a = [1, 2, 3]
a[0] = 10
a[-1] = 30
puts a
""")
        self.assertEqual(out, "10\n2\n30\n")
        for src, expected in (
            ("a = [1]\na[5]\n", "IndexError"),
            ("a = [1]\na[-5]\n", "IndexError"),
            ("a = [1]\na[5] = 2\n", "IndexError"),
            ('a = [1]\na["x"]\n', "TypeError"),
            ('a = [1]\na["x"] = 2\n', "TypeError"),
            ("1[0]\n", "TypeError"),
        ):
            with self.subTest(src=src):
                err = run_error(src)
                self.assertEqual(err.type_name, expected)

    def test_slice_length_negative(self):
        err = run_error("[1, 2].slice(0, -1)\n")
        self.assertEqual(err.type_name, "ValueError")
        err = run_error('"abc".slice(0, 1, 2)\n')
        self.assertEqual(err.type_name, "ArgumentError")


class DictMethodTests(unittest.TestCase):
    def test_dict_methods(self):
        out, _ = run("""
d = {:a => 1, :b => 2}
puts d.length
puts d.size
puts d.empty?
puts d.include?(:a)
puts d.has_key?(:z)
puts d.key?(:b)
puts d.get(:a)
puts d.get(:z) == nil
puts d.get(:z, 99)
puts d.keys
puts d.values
puts d.items
puts d
d[:c] = 3
puts d.length
puts d.remove(:b)
puts d.remove(:zzz) == nil
puts d
d.update({:d => 4})
puts d
e = d.merge({:e => 5})
puts d.length
puts e.length
puts e[:e]
d.delete(:a)
puts d.has_key?(:a)
d.clear
puts d
puts d.empty?
""")
        self.assertEqual(out, (
            "2\n2\nfalse\ntrue\nfalse\ntrue\n1\ntrue\n99\na\nb\n1\n2\n"
            "[:a, 1]\n[:b, 2]\n{:a => 1, :b => 2}\n3\n2\ntrue\n"
            "{:a => 1, :c => 3}\n{:a => 1, :c => 3, :d => 4}\n"
            "3\n4\n5\nfalse\n{}\ntrue\n"
        ))

    def test_dict_each(self):
        out, _ = run("""
d = {:a => 1, :b => 2}
def show(k, v)
  puts k.to_s + "=" + v.to_s
end
r = d.each(show)
puts r == d
""")
        self.assertEqual(out, "a=1\nb=2\ntrue\n")

    def test_dict_keys_are_typed_values(self):
        out, _ = run("""
d = {"s" => 1, 2 => "two", :sym => true, nil => "nilkey"}
puts d["s"]
puts d[2]
puts d[:sym]
puts d[nil]
d[1.5] = "float"
puts d[1.5]
puts d.length
""")
        self.assertEqual(out, "1\ntwo\ntrue\nnilkey\nfloat\n5\n")

    def test_dict_missing_and_unhashable(self):
        err = run_error('{"a" => 1}["b"]\n')
        self.assertEqual(err.type_name, "KeyError")
        err = run_error('d = {}\nd[[1]] = 1\n')
        self.assertEqual(err.type_name, "TypeError")
        err = run_error('d = {}\nd[[1]]\n')
        self.assertEqual(err.type_name, "TypeError")
        err = run_error('{"a" => 1}.merge(5)\n')
        self.assertEqual(err.type_name, "TypeError")
        err = run_error('{"a" => 1}.remove([])\n')
        self.assertEqual(err.type_name, "TypeError")


class RangeSymbolNumberNilMethodTests(unittest.TestCase):
    def test_range_methods(self):
        out, _ = run("""
def double(x)
  x * 2
end
def even(x)
  x % 2 == 0
end
r = 1..4
puts r.first
puts r.last
puts r.length
puts r.size
puts r.to_list
puts r.to_a
puts r.include?(4)
puts r.include?(5)
puts (1...4).to_list
puts r.map(double)
puts r.collect(double)
puts r.filter(even)
puts r.select(even)
puts r.reject(even)
""")
        self.assertEqual(out, (
            "1\n4\n4\n4\n1\n2\n3\n4\n1\n2\n3\n4\ntrue\nfalse\n1\n2\n3\n"
            "2\n4\n6\n8\n2\n4\n6\n8\n2\n4\n2\n4\n1\n3\n"
        ))

    def test_range_more_methods(self):
        out, _ = run("""
def add(a, b)
  a + b
end
def even(x)
  x % 2 == 0
end
r = 1..5
puts r.reduce(add)
puts r.reduce(10, add)
puts r.inject(add)
puts r.any?(even)
puts r.all?(even)
puts r.sum
puts r.join(":")
puts r.min
puts r.max
puts r.sort
puts r.count
puts r.count(2)
total = 0
def accum(x)
  total += x
end
r.each(accum)
puts total
""")
        self.assertEqual(out, (
            "15\n25\n15\ntrue\nfalse\n15\n1:2:3:4:5\n1\n5\n1\n2\n3\n4\n5\n"
            "5\n1\n15\n"
        ))

    def test_range_reversed_and_empty(self):
        out, _ = run("""
p (4..1).to_list
p (1...1).to_list
puts (4..1).first
puts (1...1).last == nil
puts (1..3).include?(2.5)
""")
        self.assertEqual(out, "[4, 3, 2, 1]\n[]\n4\ntrue\nfalse\n")

    def test_symbol_methods(self):
        out, _ = run("""
s = :hello
puts s.name
puts s.to_sym == s
puts s.to_s
puts s.inspect
puts s == :hello
puts s == :other
puts :a < :b
""")
        self.assertEqual(out, "hello\ntrue\nhello\n:hello\ntrue\nfalse\ntrue\n")

    def test_number_methods(self):
        out, _ = run("""
puts 5.abs
puts (-5).abs
puts 5.7.floor
puts 5.2.ceil
puts 3.7.round
puts 3.2.round
puts 9.sqrt
puts 4.even?
puts 3.even?
puts 4.odd?
puts 3.odd?
puts 3.9.to_int
puts 3.9.to_i
puts 3.to_float
puts 3.to_f
puts 4.5.to_f
puts 4.5.to_i
puts (-4).even?
puts true.even? if false
""")
        self.assertEqual(out, "5\n5\n5\n6\n4\n3\n3.0\ntrue\nfalse\nfalse\ntrue\n3\n3\n3.0\n3.0\n4.5\n4\ntrue\n")
        err = run_error("(-1).sqrt\n")
        self.assertEqual(err.type_name, "ValueError")

    def test_generic_methods(self):
        out, _ = run("""
puts 5.to_s
puts 5.to_str
puts 5.inspect
puts 5.type
puts 5.is_a?("int")
puts 5.is_a?(:number)
puts 5.is_a?("number")
puts 5.nil?
puts nil.nil?
puts nil.to_s == ""
puts nil.inspect
puts "s".is_a?("str")
puts [].is_a?("list")
puts {}.is_a?("dict")
""")
        self.assertEqual(out, (
            "5\n5\n5\nint\ntrue\ntrue\ntrue\nfalse\ntrue\ntrue\nnil\ntrue\ntrue\n"
            "true\n"
        ))

    def test_unknown_method(self):
        err = run_error("5.nope()\n")
        self.assertEqual(err.type_name, "NoMethodError")
        err = run_error("nil.nope\n")
        self.assertEqual(err.type_name, "NoMethodError")


class TruthinessAndFormattingTests(unittest.TestCase):
    def test_numeric_and_bool_formatting(self):
        out, _ = run("""
puts 0
puts -0
puts 1.0
puts 1.5
puts 1e20
puts 1.0 / 0.0 == nil if false
""")
        self.assertEqual(out, "0\n0\n1.0\n1.5\n1e+20\n")

    def test_inspect_strings(self):
        out, _ = run("""
p "a\\nb\\t\\"c\\\\d"
p 'literal\\n'
p :sym
p nil
p true
p 1.5
p 1..3
p 1...3
""")
        self.assertEqual(out, (
            '"a\\nb\\t\\"c\\\\d"\n'
            '"literal\\\\n"\n'
            ':sym\n'
            'nil\n'
            'true\n'
            '1.5\n'
            '1..3\n'
            '1...3\n'
        ))


if __name__ == "__main__":
    unittest.main()
