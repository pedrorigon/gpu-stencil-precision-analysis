#pragma once
#include "lowbit_field.hpp"
#include "fixed_point.hpp"
#include "emulated_float.hpp"
#include "rounded_arith.hpp"
#include <cfloat>
template<class T> struct FieldLimits {static constexpr float lo=-FLT_MAX,hi=FLT_MAX;};
template<> struct FieldLimits<double>{static constexpr double lo=-DBL_MAX,hi=DBL_MAX;};
template<> struct FieldLimits<__half>{static constexpr float lo=-65504,hi=65504;};
template<> struct FieldLimits<__nv_bfloat16>{static constexpr float lo=-0x1.fep127f,hi=0x1.fep127f;};
template<> struct FieldLimits<__nv_fp8_e4m3>{static constexpr float lo=-448,hi=448;};
template<> struct FieldLimits<__nv_fp8_e5m2>{static constexpr float lo=-57344,hi=57344;};
template<class I,int F>struct FieldLimits<stencil::FixedPoint<I,F>>{static constexpr float lo=stencil::FixedPoint<I,F>::min_value,hi=stencil::FixedPoint<I,F>::max_value;};
template<class C,class=void>struct CodecLimit{static constexpr float hi=C::kMax*C::kInvScale;};
template<class C>struct CodecLimit<C,std::void_t<typename C::L>>{static constexpr float hi=C::L::max_finite()*C::kInvScale;};
template<class C>struct FieldLimits<fletcher_field::ScaledField<C>>{static constexpr float hi=CodecLimit<C>::hi,lo=-hi;};
template<class L>struct FieldLimits<stencil::EmulatedFloat<L>>{static constexpr float hi=L::max_finite(),lo=-hi;};
// [Etapa 3]
template<class L>struct FieldLimits<stencil::RoundedFloat<L>>{static constexpr float hi=L::max_finite(),lo=-hi;};
template<class L>struct FieldLimits<stencil::PackedFloat<L>>{static constexpr float hi=L::max_finite(),lo=-hi;};
template<>struct FieldLimits<stencil::Posit16>{static constexpr float hi=stencil::Posit16::max_value,lo=-hi;};
template<>struct FieldLimits<fletcher_field::HalfPair>{static constexpr float lo=-65504,hi=65504;};
