#pragma once
#include <cstdlib>
#include <ostream>
#include <iostream>
#define CHECK(c) if (!(c)) std::abort(); else std::cerr
#define DCHECK(c) if (true) {} else std::cerr
#define CHECK_EQ(a,b) CHECK((a)==(b))
#define CHECK_LE(a,b) CHECK((a)<=(b))
#define CHECK_LT(a,b) CHECK((a)<(b))
#define CHECK_GE(a,b) CHECK((a)>=(b))
#define CHECK_GT(a,b) CHECK((a)>(b))
#define CHECK_NE(a,b) CHECK((a)!=(b))
#define DCHECK_EQ(a,b) DCHECK((a)==(b))
#define DCHECK_LE(a,b) DCHECK((a)<=(b))
#define DCHECK_LT(a,b) DCHECK((a)<(b))
#define DCHECK_GE(a,b) DCHECK((a)>=(b))
#define DCHECK_GT(a,b) DCHECK((a)>(b))
#define DCHECK_NE(a,b) DCHECK((a)!=(b))
